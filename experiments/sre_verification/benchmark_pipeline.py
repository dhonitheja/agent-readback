"""Development-only scoring orchestration. No model calls or telemetry access."""
import argparse
import hashlib
import json
from pathlib import Path
from benchmark_runner import load,manifest
from benchmark_annotation import validate,agreement,write
from benchmark_score import score,index

def read(path):
    return json.loads(path.read_bytes())

def performance(rows):
    import math
    completed=[r for r in rows if r["status"]=="completed"]
    def valid(v): return type(v) in (int,float) and math.isfinite(v) and v>=0
    times=sorted(r["elapsed_seconds"] for r in completed if valid(r.get("elapsed_seconds")))
    result={"completed":len(completed),"latency_samples":len(times),
            "mean_seconds":sum(times)/len(times) if times else None,
            "p95_seconds":times[math.ceil(.95*len(times))-1] if times else None}
    for field in ("prompt_tokens","output_tokens"):
        values=[r[field] for r in completed if type(r.get(field)) is int and r[field]>=0]
        result[field+"_total"]=sum(values) if values else None
        result[field+"_samples"]=len(values)
    return result

def evaluate(rows,sha,first,second,oracle,predictions,judge,usage,resamples=10000):
    claims=index(manifest(rows),("incident","claim_id","claim_text"))
    a=validate(claims,first); b=validate(claims,second); gold=validate(claims,oracle)
    if usage["claims_sha256"]!=sha: raise PermissionError("Claim hash mismatch")
    if usage["scope"]!="identical restricted Pod projection; not full verifier": raise ValueError("Unexpected evidence scope")
    statuses={}
    for r in usage["rows"]:
        key=(r["incident"],r["claim_id"])
        if key in statuses or r["status"] not in ("completed","outside_projection","inference_failed"): raise ValueError("Invalid usage row")
        statuses[key]=r["status"]
    if set(statuses)!=set(claims): raise ValueError("Incomplete usage coverage")
    result=score(list(gold.values()),predictions,judge,resamples)
    result["human_agreement"]=agreement(a,b)
    result["scope"]="Development-only restricted Pod comparison; candidate selection may bias results."
    result["claims_sha256"]=sha
    result["model"]=usage["model"]
    result["coverage"]={s:sum(v==s for v in statuses.values()) for s in ("completed","outside_projection","inference_failed")}
    result["judge_performance"]=performance(usage["rows"])
    result["gates"]={
        "all_inference_completed":all(v=="completed" for v in statuses.values()),
        "human_agreement":result["human_agreement"]["cohen_kappa"] is not None and result["human_agreement"]["cohen_kappa"]>=.70,
        "all_scored_classes_present":all(v["support"]>0 for v in result["verifier"]["per_class"].values()),
        "independence_verified":False,
        "heldout_evaluation":False,
        "leakage_assessed":False}
    result["decision"]="not_established"
    return result

def main():
    p=argparse.ArgumentParser()
    for name in ("claims","first","second","oracle","paired","output"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--claims-sha256",required=True)
    p.add_argument("--oracle-sha256",required=True)
    a=p.parse_args()
    rows,sha=load(a.claims)
    if sha!=a.claims_sha256: raise PermissionError("Claim hash mismatch")
    raw=a.oracle.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=a.oracle_sha256: raise PermissionError("Oracle hash mismatch")
    result=evaluate(rows,sha,read(a.first),read(a.second),json.loads(raw),read(a.paired/"predictions.json"),read(a.paired/"judge.json"),read(a.paired/"usage.json"))
    result["oracle_sha256"]=a.oracle_sha256
    write(a.output,result)
    print("Development report written; no acceptance decision established.")
if __name__=="__main__": main()
