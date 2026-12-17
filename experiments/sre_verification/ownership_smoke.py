"""Generated ownership controls, not independent accuracy."""
import json
from pathlib import Path
from collections import Counter
from claims import Claim,Verdict
from text_ownership import parse_owners
from report import evaluate
from sandbox import check

def main():
    root=Path("data")
    rows=json.loads((root/"vault/pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    cases=[r for r in rows if r["split"]=="development"]
    if len(cases)!=3: raise ValueError("Expected three development cases")
    for i,row in enumerate(cases,1):
        key=row["opaque_id"]
        if len(key)!=64 or any(c not in "0123456789abcdef" for c in key): raise ValueError("Invalid ID")
        path=root/"sandbox"/key
        check(path)
        edges=parse_owners(json.loads((path/"k8s_states.json").read_text(encoding="utf-8")))
        claims=[]
        for (ns,kind,pod),refs in edges.items():
            if kind!="Pod": continue
            targets={(r[0],r[1]) for r in refs}
            if len(targets)!=1: continue
            k,rs=next(iter(targets))
            if k!="ReplicaSet": continue
            parents={(r[0],r[1]) for r in edges.get((ns,"ReplicaSet",rs),[])}
            if len(parents)!=1: continue
            k,d=next(iter(parents))
            if k!="Deployment": continue
            claims.extend([Claim(ns,"Deployment",d,"owns_pod_by_name",pod),Claim(ns,"Deployment",d+"-negative-control","owns_pod_by_name",pod)])
        results=evaluate(path,claims)
        counts=Counter(r["result"]["verdict"] for r in results)
        print(json.dumps({"case":i,"complete_name_chains":len(claims)//2,"verdicts":counts}))
        if any(r["result"]["verdict"]!=(Verdict.VERIFIED if j%2==0 else Verdict.CONTRADICTED) for j,r in enumerate(results)):
            raise RuntimeError("Ownership regression")
if __name__=="__main__": main()
