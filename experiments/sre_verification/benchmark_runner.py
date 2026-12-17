"""No oracle, held-out capture, or model access during prediction."""
import argparse
import hashlib
import json
from pathlib import Path
from dataclasses import asdict
from claims import Claim
from report import evaluate
from freeze_development import verify
from benchmark_annotation import write

def load(path):
    raw=path.read_bytes()
    rows=json.loads(raw)
    if not isinstance(rows,list) or not 1<=len(rows)<=300: raise ValueError("Expected 1–300 claims")
    seen=set()
    for r in rows:
        if set(r)!={"incident","claim_id","claim"} or r["incident"] not in ("dev1","dev2","dev3") or not isinstance(r["claim_id"],str) or not r["claim_id"].strip(): raise ValueError("Invalid development claim")
        key=(r["incident"],r["claim_id"])
        if key in seen: raise ValueError("Duplicate claim")
        seen.add(key)
        Claim(**r["claim"])
    return rows,hashlib.sha256(raw).hexdigest()

def manifest(rows):
    return [{"incident":r["incident"],"claim_id":r["claim_id"],"claim_text":json.dumps(asdict(Claim(**r["claim"])),sort_keys=True)} for r in rows]

def predict(root,rows):
    freeze=root/"vault"/"development-freeze.json"
    verify(root,freeze)
    ids=sorted(json.loads(freeze.read_bytes())["cases"])
    if len(ids)!=3: raise PermissionError("Unexpected split")
    results=[]
    for incident in ("dev1","dev2","dev3"):
        batch=[r for r in rows if r["incident"]==incident]
        if not batch: continue
        case=root/"sandbox"/ids[int(incident[-1])-1]
        outputs=evaluate(case,[Claim(**r["claim"]) for r in batch])
        if len(outputs)!=len(batch): raise RuntimeError("Incomplete predictions")
        results.extend({"incident":incident,"claim_id":r["claim_id"],"verdict":o["result"]["verdict"]} for r,o in zip(batch,outputs))
    verify(root,freeze)
    return results

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["prepare","predict","map"])
    p.add_argument("--claims",type=Path)
    p.add_argument("--claims-sha256")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parent/"data"
    if a.action=="map":
        freeze=root/"vault"/"development-freeze.json"
        verify(root,freeze)
        write(a.output,{"dev"+str(i+1):str(root/"sandbox"/key) for i,key in enumerate(sorted(json.loads(freeze.read_bytes())["cases"]))})
        return
    if not a.claims: p.error("--claims required")
    rows,sha=load(a.claims)
    if a.action=="predict" and sha!=a.claims_sha256: raise PermissionError("Typed claim hash mismatch")
    write(a.output,manifest(rows) if a.action=="prepare" else predict(root,rows))
    print("Typed claim SHA256:",sha)
    print("Output SHA256:",hashlib.sha256(a.output.read_bytes()).hexdigest())
if __name__=="__main__": main()
