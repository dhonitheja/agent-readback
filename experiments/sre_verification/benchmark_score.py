"""Score independently annotated claims; never opens telemetry or calls models."""
import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

LABELS=("VERIFIED","CONTRADICTED","UNSUPPORTED")
ABSTAIN=("INSUFFICIENT_TELEMETRY","NOT_VERIFIABLE","INVALID_CLAIM","LITERAL_PRESENT")
ALL=set(LABELS+ABSTAIN)

def index(rows, fields):
    out={}
    for r in rows:
        if set(r)!=set(fields) or not all(isinstance(r[k],str) and r[k].strip() for k in fields):
            raise ValueError("Invalid benchmark row")
        key=(r["incident"],r["claim_id"])
        if key in out: raise ValueError("Duplicate claim")
        out[key]=r
    return out

def metrics(pairs):
    eligible=[(a,b) for a,b in pairs if a in LABELS]
    per={}
    for label in LABELS:
        tp=sum(a==b==label for a,b in eligible)
        fp=sum(a!=label and b==label for a,b in eligible)
        fn=sum(a==label and b!=label for a,b in eligible)
        precision=tp/(tp+fp) if tp+fp else 0
        recall=tp/(tp+fn) if tp+fn else 0
        per[label]={"precision":precision,"recall":recall,"f1":2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,"support":tp+fn}
    def ratio(n,d): return n/d if d else None
    verified=sum(a=="VERIFIED" for a,b in eligible)
    nonverified=len(eligible)-verified
    return {"macro_f1":sum(v["f1"] for v in per.values())/3 if eligible else None,
            "per_class":per,"eligible":len(eligible),"excluded_oracle":len(pairs)-len(eligible),
            "false_flag_rate":ratio(sum(a=="VERIFIED" and b in ("CONTRADICTED","UNSUPPORTED") for a,b in eligible),verified),
            "false_verified_rate":ratio(sum(a!="VERIFIED" and b=="VERIFIED" for a,b in eligible),nonverified),
            "abstention_rate":ratio(sum(b in ABSTAIN for a,b in pairs),len(pairs)),
            "verified_oracle_abstention_rate":ratio(sum(a=="VERIFIED" and b in ABSTAIN for a,b in eligible),verified),
            "confusion":[{"oracle":a,"prediction":b,"count":n} for (a,b),n in sorted(Counter(pairs).items())]}

def score(oracle,predictions,judge, resamples=10000):
    gold=index(oracle,("incident","claim_id","verdict","evidence_note"))
    pred=index(predictions,("incident","claim_id","verdict"))
    base=index(judge,("incident","claim_id","verdict"))
    if not gold or set(gold)!=set(pred) or set(gold)!=set(base): raise ValueError("Exact paired claim coverage required")
    if any(r["verdict"] not in ALL for rows in (gold,pred,base) for r in rows.values()): raise ValueError("Unknown verdict")
    groups=defaultdict(list)
    for k in sorted(gold): groups[k[0]].append((gold[k]["verdict"],pred[k]["verdict"],base[k]["verdict"]))
    def calculate(rows):
        a=metrics([(x,y) for x,y,z in rows]); b=metrics([(x,z) for x,y,z in rows])
        delta=a["macro_f1"]-b["macro_f1"] if a["macro_f1"] is not None else None
        return a,b,delta
    rows=[r for group in groups.values() for r in group]
    a,b,delta=calculate(rows)
    rng=random.Random(42); ids=sorted(groups); draws=[]
    for _ in range(resamples):
        sample=[r for i in rng.choices(ids,k=len(ids)) for r in groups[i]]
        _,_,d=calculate(sample)
        if d is not None: draws.append(d)
    draws.sort()
    ci=[draws[int(.025*(len(draws)-1))],draws[int(.975*(len(draws)-1))]] if draws else None
    return {"incidents":len(ids),"claims":len(rows),"verifier":a,"judge":b,"macro_f1_delta":delta,
            "incident_bootstrap_delta_95":ci,"bootstrap_seed":42,"bootstrap_valid_resamples":len(draws),
            "baseline_unsupported_or_contradicted_rate":sum(x in ("UNSUPPORTED","CONTRADICTED") for x,y,z in rows)/len(rows),
            "human_agreement":None,"semantic_claim_coverage":None,"leakage_status":"not_assessed",
            "decision":"not_established","scope":"Exploratory paired structured-claim scoring; oracle independence must be established separately."}

def main():
    p=argparse.ArgumentParser()
    for name in ("oracle","predictions","judge","output"): p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--oracle-sha256",required=True)
    a=p.parse_args()
    raw=a.oracle.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=a.oracle_sha256.lower(): raise PermissionError("Oracle hash mismatch")
    result=score(json.loads(raw),json.loads(a.predictions.read_bytes()),json.loads(a.judge.read_bytes()))
    result["oracle_sha256"]=a.oracle_sha256.lower()
    with a.output.open("x",encoding="utf-8") as f: json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))
if __name__=="__main__": main()
