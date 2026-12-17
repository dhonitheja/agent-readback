"""Host-only annotation tooling. No telemetry, predictions or model access."""
import argparse
import hashlib
import json
from pathlib import Path
from benchmark_score import ALL, index

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def load_claims(path):
    raw=path.read_bytes()
    rows=json.loads(raw)
    if not isinstance(rows,list) or not rows:
        raise ValueError("Nonempty claim list required")
    claims=index(rows,("incident","claim_id","claim_text"))
    return claims,digest(raw)

def template(claims):
    return [{"incident":k[0],"claim_id":k[1],"verdict":"","evidence_note":""} for k in sorted(claims)]

def validate(claims,rows):
    labels=index(rows,("incident","claim_id","verdict","evidence_note"))
    if set(labels)!=set(claims): raise ValueError("Exact claim coverage required")
    if any(r["verdict"] not in ALL or r["verdict"]=="INVALID_CLAIM" or len(r["evidence_note"].strip())<15 for r in labels.values()):
        raise ValueError("Valid verdict and substantive evidence note required")
    return labels

def agreement(a,b):
    if not a or set(a)!=set(b): raise ValueError("Paired annotations required")
    n=len(a)
    observed=sum(a[k]["verdict"]==b[k]["verdict"] for k in a)/n
    expected=sum(sum(r["verdict"]==v for r in a.values())*sum(r["verdict"]==v for r in b.values()) for v in ALL)/(n*n)
    return {"claims":n,"observed_agreement":observed,"cohen_kappa":(observed-expected)/(1-expected) if expected<1 else None,
            "disagreements":[{"incident":k[0],"claim_id":k[1],"reviewer_a":a[k]["verdict"],"reviewer_b":b[k]["verdict"]} for k in sorted(a) if a[k]["verdict"]!=b[k]["verdict"]]}

def write(path,obj):
    with path.open("x",encoding="utf-8") as f: json.dump(obj,f,indent=2,ensure_ascii=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["prepare","freeze","agreement"])
    p.add_argument("--claims",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--claims-sha256")
    p.add_argument("--annotations",type=Path)
    p.add_argument("--second",type=Path)
    a=p.parse_args()
    claims,sha=load_claims(a.claims)
    if a.action=="prepare":
        write(a.output,template(claims))
        print("Claim SHA256:",sha)
        return
    if a.claims_sha256!=sha: raise PermissionError("Claim manifest hash mismatch")
    if not a.annotations: p.error("--annotations required")
    rows=json.loads(a.annotations.read_bytes())
    labels=validate(claims,rows)
    if a.action=="agreement":
        if not a.second: p.error("--second required")
        write(a.output,agreement(labels,validate(claims,json.loads(a.second.read_bytes()))))
    else:
        write(a.output,[labels[k] for k in sorted(labels)])
        print("Oracle SHA256:",digest(a.output.read_bytes()))
    print("Claim SHA256:",sha)
if __name__=="__main__": main()
