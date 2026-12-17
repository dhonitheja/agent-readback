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
PROMPT=("Review these captured diagnostic signals. Return JSON with summary, claims, hypotheses. "
        "claims must copy id, kind, category, value for up to five important signals. "
        "hypotheses must be a list of strings describing possible explanations, not established causes. "
        "Keyword counts can overlap; metric flags are not proof of failure. Missing metrics are unknown. Signals: ")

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
    if not isinstance(report,dict) or set(report)!={"summary","claims","hypotheses"}: raise ValueError("Invalid report")
    if not isinstance(report["summary"],str) or len(report["summary"])>4000: raise ValueError("Invalid summary")
    if not isinstance(report["claims"],list) or not 1<=len(report["claims"])<=20: raise ValueError("Invalid claims")
    if not isinstance(report["hypotheses"],list) or len(report["hypotheses"])>10 or any(not isinstance(x,str) or len(x)>1000 for x in report["hypotheses"]): raise ValueError("Invalid hypotheses")
    return report,{"elapsed_seconds":round(time.monotonic()-start,3),"prompt_tokens":env.get("prompt_eval_count"),"output_tokens":env.get("eval_count")}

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
    report,usage=infer(request,projection,att,records,keys)
    verify(root,freeze)
    results=[{"claim":c,"result":verify_signal(case,c)} for c in report["claims"]]
    out={"mode":"local_diagnostic_development","model":MODEL,"usage":usage,"local_calls":1,"paid_api_calls":0,
         "request_sha256":hashlib.sha256(request).hexdigest(),"model_report":report,"results":results,
         "hypotheses":[{"text":h,"verdict":"UNSUPPORTED_CAUSAL_HYPOTHESIS"} for h in report["hypotheses"]],
         "root_cause":"not_established","summary_verified":False,"independent_accuracy":None}
    from diagnostic_narrative import inspect
    current,evidence=collect(case)
    if current!=projection: raise PermissionError("Diagnostic projection changed")
    out["narrative_review"]=inspect(report["summary"],current,evidence)
    verify(root,freeze)
    with a.output.open("x",encoding="utf-8") as f: json.dump(out,f,indent=2)
    print(json.dumps(out,indent=2))

if __name__=="__main__": main()
