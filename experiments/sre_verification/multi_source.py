"""Local-only diagnostic investigation; causal hypotheses remain unverified."""
import argparse
import hashlib
import http.client
import json
import sys
import time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from public_authorization import canonical, DOMAINS, verify_chain
from host_signer import issue
from offline_workflow import prepare
from freeze_development import verify
from diagnostic_evidence import collect, verify_signal
from audit_dispositions import scan_canaries

MODEL="qwen2.5:3b"
PROMPT=("Select one to five relevant evidence IDs. Return JSON with evidence_ids and hypotheses. "
        "Each hypothesis must contain only type and evidence_ids. Allowed types: "
        "SERVICE_CONNECTIVITY_ISSUE, TIMEOUT_ISSUE, ERROR_SOURCE, METRIC_DEVIATION. "
        "Use only matching positive signals. No free text. Signals: ")

def build_request(projection):
    data=canonical(projection)
    if len(data)>8000: raise ValueError("Diagnostic payload too large")
    return canonical({"model":MODEL,"prompt":PROMPT+data.decode(),"stream":False,"format":"json",
                      "options":{"temperature":0,"num_ctx":4096,"num_predict":768}})

def infer(request,projection,att,records,keys):
    if request!=build_request(projection): raise PermissionError("Request mismatch")
    verify_chain(records,keys,request,att,canonical(projection),MODEL)
    conn=http.client.HTTPConnection("127.0.0.1",11434,timeout=120)
    start=time.monotonic()
    try:
        conn.request("POST","/api/generate",body=request,headers={"Content-Type":"application/json"})
        response=conn.getresponse()
        if response.status!=200: raise RuntimeError("Ollama HTTP "+str(response.status))
        raw=response.read(262145)
        if len(raw)>262144: raise ValueError("Response too large")
    finally: conn.close()
    env=json.loads(raw)
    if env.get("done") is not True or env.get("done_reason")=="length": raise ValueError("Incomplete output")
    report=json.loads(env["response"])
    if not isinstance(report,dict) or set(report)!={"evidence_ids","hypotheses"}: raise ValueError("Invalid report")
    if not isinstance(report["evidence_ids"],list) or not 1<=len(report["evidence_ids"])<=5: raise ValueError("Invalid selection")
    if not isinstance(report["hypotheses"],list) or len(report["hypotheses"])>10: raise ValueError("Invalid hypotheses")
    return report,{"elapsed_seconds":round(time.monotonic()-start,3),"prompt_tokens":env.get("prompt_eval_count"),"output_tokens":env.get("eval_count")}

def infer_or_fallback(request,projection,att,records,keys):
    # Validate authorization outside the recoverable model boundary.
    if request!=build_request(projection): raise PermissionError('Request mismatch')
    verify_chain(records,keys,request,att,canonical(projection),MODEL)
    failure=None
    try:
        report,usage=infer(request,projection,att,records,keys)
        ids_selected=report["evidence_ids"]
        if any(type(x) is not str for x in ids_selected) or len(set(ids_selected))!=len(ids_selected):
            raise ValueError("Invalid selection")
    except (OSError,http.client.HTTPException,RuntimeError,ValueError,TypeError,KeyError,AttributeError,RecursionError) as exc:
        # Authorization errors are OSError subclasses; never downgrade them.
        if isinstance(exc,PermissionError): raise
        failure=type(exc).__name__
        report={"evidence_ids":[],"hypotheses":[]}
        usage={"elapsed_seconds":None,"prompt_tokens":None,"output_tokens":None}
    return report,usage,failure

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--case",type=int,choices=[1,2,3],required=True)
    for arg in ("host","resolutions","output"): p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    if not sys.stdin.isatty(): raise PermissionError("Interactive approval required")
    if a.output.exists(): raise FileExistsError(a.output)
    root=Path("data").resolve()
    freeze=root/"vault"/"development-freeze.json"
    verify(root,freeze)
    rows=json.loads((root/"vault"/"pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    case=root/"sandbox"/[r for r in rows if r["split"]=="development"][a.case-1]["opaque_id"]
    audit=root/"vault"/"audit_findings.json"
    ids={hashlib.sha256(canonical(row)).hexdigest() for row in json.loads(audit.read_text(encoding="utf-8"))[case.name]}
    resolutions=json.loads(a.resolutions.read_text(encoding="utf-8-sig"))
    att,_,_,aliases=prepare(case,audit,ids,resolutions)
    projection,_=collect(case)
    request=build_request(projection)
    canaries={v for parts in aliases.values() for v in parts if isinstance(v,str) and v.strip()}
    logs=json.loads((case/"logs.json").read_text(encoding="utf-8"))
    if isinstance(logs,dict): canaries.update(k for k in logs if isinstance(k,str) and k.strip())
    scan_canaries(request,canaries)
    print(request.decode())
    print("Request SHA256:",hashlib.sha256(request).hexdigest())
    if input("Authorize local diagnostic inference? Type APPROVE: ")!="APPROVE": raise PermissionError("Denied")
    verify(root,freeze)
    if prepare(case,audit,ids,resolutions)[0]!=att or collect(case)[0]!=projection: raise PermissionError("Inputs changed")
    records,keys={},{}
    parent=None
    for domain,value in zip(DOMAINS,(att,canonical(projection),request)):
        key=Ed25519PrivateKey.from_private_bytes((a.host/"keys"/(domain+".key")).read_bytes())
        keys[domain]=(a.host/"keys"/(domain+".pub")).read_bytes()
        records[domain]=issue(key,domain,value,MODEL,parent)
        parent=hashlib.sha256(canonical(records[domain])).hexdigest()
    report,usage,failure=infer_or_fallback(request,projection,att,records,keys)
    verify(root,freeze)
    from grounded_renderer import render
    current,evidence=collect(case)
    if current!=projection: raise PermissionError("Diagnostic projection changed")
    grounded=render(report["evidence_ids"],current,evidence,lambda row:verify_signal(case,row))
    results=[{"claim":f["observation"],"result":{"verdict":"VERIFIED","evidence":f["evidence"]}} for f in grounded["findings"]]
    from controlled_hypotheses import evaluate
    hypotheses=evaluate(report["hypotheses"],grounded["findings"])
    out={"mode":"local_diagnostic_development","model":MODEL,"usage":usage,"local_calls":1,"paid_api_calls":0,
         "request_sha256":hashlib.sha256(request).hexdigest(),"model_report":report,"results":results,"inference_status":"fallback" if failure else "completed","inference_failure":failure,
         "hypotheses":hypotheses["accepted"],"rejected_hypotheses":hypotheses["rejected"],
         "root_cause":"not_established","summary_verified":False,"independent_accuracy":None}
    from fallback_recommendations import recommend
    out["grounded_report"]=grounded
    out["recommended_checks"]=recommend(grounded)
    verify(root,freeze)
    with a.output.open("x",encoding="utf-8") as f: json.dump(out,f,indent=2)
    print(json.dumps(out,indent=2))

if __name__=="__main__": main()
