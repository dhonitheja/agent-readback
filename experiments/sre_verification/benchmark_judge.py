"""Exploratory restricted-evidence baseline, not an equal-information comparison."""
import argparse
import hashlib
import http.client
import json
import time
from pathlib import Path
from benchmark_runner import load
from benchmark_annotation import write
from benchmark_score import LABELS,ABSTAIN
from claims import Claim
from freeze_development import verify
from secure_gateway import project_with_mapping,ENUMS,NUMERIC

MODEL="qwen2.5:3b"
ALLOWED=set(LABELS+ABSTAIN)-{"INVALID_CLAIM"}
def request_for(claim,projection,mapping):
    if claim.kind!="Pod" or claim.uid is not None or claim.time_scope!="snapshot": return None
    if claim.predicate in NUMERIC:
        if type(claim.expected) is not int or not 0<=claim.expected<=1000000: return None
    elif claim.predicate in ENUMS:
        if claim.expected not in ENUMS[claim.predicate]: return None
    else: return None
    aliases=[a for a,k in mapping.items() if k==(claim.namespace,claim.name,claim.container)]
    if len(aliases)!=1: return None
    evidence=[r for r in projection["observations"] if r["entity"]==aliases[0]]
    payload={"claim":{"entity":aliases[0],"predicate":claim.predicate,"expected":claim.expected},"observations":evidence}
    prompt="Judge the claim using only supplied observations. Missing or conflicting evidence is INSUFFICIENT_TELEMETRY. Return only JSON with verdict. Allowed: "+", ".join(sorted(ALLOWED))+". Data: "+json.dumps(payload,sort_keys=True)
    raw=json.dumps({"model":MODEL,"prompt":prompt,"format":"json","stream":False,"options":{"temperature":0,"num_ctx":4096,"num_predict":128}},sort_keys=True).encode()
    return raw if len(raw)<=6000 else None

def infer(raw):
    conn=http.client.HTTPConnection("127.0.0.1",11434,timeout=60)
    start=time.monotonic()
    try:
        conn.request("POST","/api/generate",body=raw,headers={"Content-Type":"application/json"})
        response=conn.getresponse()
        if response.status!=200: raise RuntimeError("Ollama HTTP failure")
        data=json.loads(response.read(65537))
        result=json.loads(data["response"])
        if not isinstance(result,dict) or set(result)!={"verdict"} or result["verdict"] not in ALLOWED: raise ValueError("Invalid judge verdict")
        return result["verdict"],{"elapsed_seconds":time.monotonic()-start,"prompt_tokens":data.get("prompt_eval_count"),"output_tokens":data.get("eval_count")}
    finally: conn.close()

def prepare(root,rows):
    freeze=root/"vault"/"development-freeze.json"
    verify(root,freeze)
    ids=sorted(json.loads(freeze.read_bytes())["cases"])
    cache={}
    out=[]
    for r in rows:
        incident=r["incident"]
        if incident not in ("dev1","dev2","dev3"): raise PermissionError("Development only")
        if incident not in cache:
            case=root/"sandbox"/ids[int(incident[-1])-1]
            cache[incident]=project_with_mapping(json.loads((case/"k8s_states.json").read_bytes()))
        out.append(request_for(Claim(**r["claim"]),*cache[incident]))
    verify(root,freeze)
    return out

def run(rows,requests,call=infer):
    if len(rows)!=len(requests): raise ValueError("Incomplete request coverage")
    predictions=[]; usage=[]
    for r,raw in zip(rows,requests):
        status="completed"; stats={}
        if raw is None: verdict="INSUFFICIENT_TELEMETRY";status="outside_projection"
        else:
            try: verdict,stats=call(raw)
            except (OSError,http.client.HTTPException,ValueError,TypeError,KeyError,RuntimeError):
                verdict="INSUFFICIENT_TELEMETRY";status="inference_failed"
        key={"incident":r["incident"],"claim_id":r["claim_id"]}
        predictions.append(dict(key,verdict=verdict))
        usage.append(dict(key,status=status,**stats))
    return predictions,usage

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--claims",type=Path,required=True)
    p.add_argument("--claims-sha256",required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--usage",type=Path,required=True)
    a=p.parse_args()
    if a.output.exists() or a.usage.exists() or a.output.resolve()==a.usage.resolve(): raise FileExistsError("Choose new distinct outputs")
    rows,sha=load(a.claims)
    if sha!=a.claims_sha256: raise PermissionError("Claim hash mismatch")
    root=Path(__file__).resolve().parent/"data"
    requests=prepare(root,rows)
    for raw in requests:
        if raw is not None: print(raw.decode())
    print("Request batch SHA256:",hashlib.sha256(json.dumps([r.decode() if r else None for r in requests]).encode()).hexdigest())
    import sys
    if not sys.stdin.isatty() or input("Authorize exact local requests? Type APPROVE: ")!="APPROVE": raise PermissionError("Approval required")
    predictions,usage=run(rows,requests)
    verify(root,root/"vault"/"development-freeze.json")
    write(a.output,predictions)
    write(a.usage,{"model":MODEL,"claims_sha256":sha,"scope":"restricted pod observations only; unequal evidence versus full verifier","paid_api_calls":0,"rows":usage})
if __name__=="__main__": main()
