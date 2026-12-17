"""Compare deterministic rules and local judge on identical projected observations."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from benchmark_runner import load
from benchmark_judge import prepare,run,MODEL
from benchmark_annotation import write
from freeze_development import verify

def rule(raw):
    if raw is None: return "INSUFFICIENT_TELEMETRY"
    prompt=json.loads(raw)["prompt"]
    data=json.loads(prompt.split(". Data: ",1)[1])
    c=data["claim"]
    values={r["value"] for r in data["observations"] if r["entity"]==c["entity"] and r["predicate"]==c["predicate"]}
    if len(values)!=1: return "INSUFFICIENT_TELEMETRY"
    return "VERIFIED" if c["expected"] in values else "CONTRADICTED"

def paired(rows,requests,call=None):
    if len(rows)!=len(requests): raise ValueError("Incomplete request coverage")
    predictions=[{"incident":r["incident"],"claim_id":r["claim_id"],"verdict":rule(raw)} for r,raw in zip(rows,requests)]
    judge,usage=run(rows,requests) if call is None else run(rows,requests,call)
    return predictions,judge,usage

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--claims",type=Path,required=True)
    p.add_argument("--claims-sha256",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.output.exists(): raise FileExistsError("Choose new output directory")
    rows,sha=load(a.claims)
    if sha!=a.claims_sha256: raise PermissionError("Claim hash mismatch")
    root=Path(__file__).resolve().parent/"data"
    requests=prepare(root,rows)
    for raw in requests:
        if raw: print(raw.decode())
    digest=hashlib.sha256(json.dumps([r.decode() if r else None for r in requests]).encode()).hexdigest()
    print("Batch SHA256:",digest)
    if not sys.stdin.isatty() or input("Authorize exact local requests? Type APPROVE: ")!="APPROVE": raise PermissionError("Approval required")
    predictions,judge,usage=paired(rows,requests)
    verify(root,root/"vault"/"development-freeze.json")
    a.output.mkdir()
    write(a.output/"predictions.json",predictions)
    write(a.output/"judge.json",judge)
    write(a.output/"usage.json",{"model":MODEL,"claims_sha256":sha,"batch_sha256":digest,"scope":"identical restricted Pod projection; not full verifier","eligible_requests":sum(r is not None for r in requests),"inference_failures":sum(r["status"]=="inference_failed" for r in usage),"rows":usage})
if __name__=="__main__": main()
