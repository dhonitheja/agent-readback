"""Local human workflow; never reads predictions or held-out captures."""
import argparse
import json
from pathlib import Path
from dataclasses import asdict
from claims import Claim
from benchmark_annotation import load_claims,validate,write
from benchmark_score import LABELS,ABSTAIN

def author(ask=input):
    rows=[]
    while len(rows)<300:
        incident=ask("Incident dev1/dev2/dev3 (blank to finish): ").strip()
        if not incident: break
        if incident not in ("dev1","dev2","dev3"):
            print("Development incidents only");continue
        try:
            raw=json.loads(ask("Typed claim JSON: "))
            claim=Claim(**raw)
            if not all(isinstance(getattr(claim,k),str) and getattr(claim,k).strip() for k in ("namespace","kind","name","predicate")):
                raise ValueError("Invalid identity")
            if type(claim.expected) not in (str,int): raise ValueError("Invalid expected value")
        except (ValueError,TypeError,KeyError) as e:
            print("Invalid claim:",e);continue
        rows.append({"incident":incident,"claim_id":"c%03d"%(len(rows)+1),"claim":asdict(claim)})
    if not rows: raise ValueError("No claims authored")
    return rows

def annotate(claims,ask=input):
    allowed=LABELS+tuple(v for v in ABSTAIN if v!="INVALID_CLAIM")
    rows=[]
    for key in sorted(claims):
        print("\n",key,claims[key]["claim_text"])
        print("Labels:",", ".join(allowed))
        while True:
            verdict=ask("Verdict: ").strip().upper()
            if verdict in allowed: break
        while True:
            note=ask("Evidence pointer and reasoning (15+ characters): ").strip()
            if len(note)>=15: break
        rows.append({"incident":key[0],"claim_id":key[1],"verdict":verdict,"evidence_note":note})
    validate(claims,rows)
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["author","annotate"])
    p.add_argument("--claims",type=Path)
    p.add_argument("--claims-sha256")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.output.exists(): raise FileExistsError(a.output)
    if a.action=="author": rows=author()
    else:
        if not a.claims: p.error("--claims required")
        claims,sha=load_claims(a.claims)
        if sha!=a.claims_sha256: raise PermissionError("Claim manifest hash mismatch")
        rows=annotate(claims)
    write(a.output,rows)
    print("Saved",len(rows),"rows")
if __name__=="__main__": main()
