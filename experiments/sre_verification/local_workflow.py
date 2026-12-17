"""Explicitly authorized, loopback-only local inference. No cloud transport."""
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
from provider_gateway_v2 import restricted_payload
from freeze_development import verify
from reliable_review import review
from audit_dispositions import scan_canaries

MODEL = "qwen2.5:3b"
PROMPT = ("Using only these snapshot observations, return JSON with summary and claims. "
          "Each claim has entity, predicate, value. Select at most five relevant claims. "
          "Do not infer causes or current health. Observations: ")
LIMIT = 262144

def build_request(data):
    payload = restricted_payload(data)
    if len(payload) > 8000:
        raise ValueError("Payload exceeds initial local context budget")
    return canonical({"model":MODEL,"prompt":PROMPT+payload.decode(),
        "stream":False,"format":"json","options":{"temperature":0,"num_ctx":4096,"num_predict":512}})

def infer(request, attestation, data, records, keys):
    if request != build_request(data):
        raise PermissionError("Unexpected local request")
    verify_chain(records,keys,request,attestation,data,MODEL)
    conn = http.client.HTTPConnection("127.0.0.1",11434,timeout=120)
    start = time.monotonic()
    try:
        conn.request("POST","/api/generate",body=request,headers={"Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("Local model HTTP failure: "+str(response.status))
        raw = response.read(LIMIT+1)
        if len(raw)>LIMIT: raise ValueError("Oversized model response")
    finally:
        conn.close()
    envelope=json.loads(raw)
    if envelope.get("done") is not True or envelope.get("done_reason")=="length":
        raise ValueError("Incomplete model output")
    report=json.loads(envelope["response"])
    if not isinstance(report,dict) or set(report)!={"summary","claims"} or not isinstance(report["summary"],str) or len(report["summary"])>4000 or not isinstance(report["claims"],list) or not 1<=len(report["claims"])<=100:
        raise ValueError("Invalid model report")
    return report,{"elapsed_seconds":round(time.monotonic()-start,3),
        "prompt_tokens":envelope.get("prompt_eval_count"),"output_tokens":envelope.get("eval_count")}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--case",type=int,choices=[1,2,3],required=True)
    parser.add_argument("--host",type=Path,required=True)
    parser.add_argument("--resolutions",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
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
    att,data,_,aliases=prepare(case,audit,ids,resolutions)
    request=build_request(data)
    canaries={v for parts in aliases.values() for v in parts if isinstance(v,str) and v.strip()}
    logs=json.loads((case/"logs.json").read_text(encoding="utf-8"))
    if isinstance(logs,dict): canaries.update(k for k in logs if isinstance(k,str) and k.strip())
    scan_canaries(request,canaries)
    print(request.decode())
    print("Request SHA256:",hashlib.sha256(request).hexdigest())
    if input("Authorize local Ollama inference? Type APPROVE: ")!="APPROVE": raise PermissionError("Denied")
    verify(root,freeze)
    if prepare(case,audit,ids,resolutions)[:2]!=(att,data): raise PermissionError("Inputs changed")
    records,keys={},{}
    parent=None
    for domain,value in zip(DOMAINS,(att,data,request)):
        key=Ed25519PrivateKey.from_private_bytes((a.host/"keys"/(domain+".key")).read_bytes())
        keys[domain]=(a.host/"keys"/(domain+".pub")).read_bytes()
        records[domain]=issue(key,domain,value,MODEL,parent)
        parent=hashlib.sha256(canonical(records[domain])).hexdigest()
    report,usage=infer(request,att,data,records,keys)
    verify(root,freeze)
    result=review(case,report,aliases)
    from narrative_review import inspect_narrative
    result['narrative_review']=inspect_narrative(case,report,aliases,json.loads(data)['observations'])
    verify(root,freeze)
    out={"mode":"local_llm_development","model":MODEL,"local_calls":1,"paid_api_calls":0,
         "request_sha256":hashlib.sha256(request).hexdigest(),"usage":usage,"model_report":report,
         "review":result,"independent_accuracy":None}
    with a.output.open("x",encoding="utf-8") as f: json.dump(out,f,indent=2,default=lambda x:x.value)
    print(json.dumps({"usage":usage,"verdicts":[r["result"]["verdict"] for r in result["results"]]},default=lambda x:x.value))

if __name__=="__main__": main()
