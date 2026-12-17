"""Local diagnostic evidence projection. No raw logs or metric names in projection."""
import json
from pathlib import Path
from sandbox import check
from log_findings import findings
from incident_analysis import screen_metrics

def collect(case):
    case=Path(case)
    check(case)
    streams=findings(json.loads((case/"logs.json").read_text(encoding="utf-8")))
    metrics=screen_metrics(case/"metrics.csv")
    rows=[]
    evidence={}
    for i,stream in enumerate(streams[:10],1):
        for category,count in stream["counts"].items():
            if count:
                key="signal_"+str(len(rows)+1)
                rows.append({"id":key,"kind":"log_keyword_count","category":category,"value":count})
                evidence[key]=stream["evidence"][category]
    for flag in metrics["flags"][:10]:
        key="signal_"+str(len(rows)+1)
        rows.append({"id":key,"kind":"metric_outlier","category":flag["direction"],"value":1})
        evidence[key]=[flag["evidence"]]
    return {"schema":"diagnostic-signals-v1","signals":rows,"metric_status":metrics["status"]},evidence

def verify_signal(case,claim):
    if not isinstance(claim,dict) or set(claim)!={"id","kind","category","value"} or type(claim["value"]) is not int:
        return {"verdict":"INVALID_CLAIM","evidence":[]}
    projection,evidence=collect(case)
    row=next((r for r in projection["signals"] if r["id"]==claim["id"]),None)
    if row is None or any(row[k]!=claim[k] for k in ("kind","category")):
        return {"verdict":"UNSUPPORTED","evidence":[]}
    return {"verdict":"VERIFIED" if row["value"]==claim["value"] else "CONTRADICTED",
            "evidence":evidence[row["id"]],"scope":"captured diagnostic signal only; no causal inference"}

if __name__=="__main__":
    from freeze_development import verify
    root=Path("data")
    freeze=root/"vault"/"development-freeze.json"
    verify(root,freeze)
    for case in sorted((root/"sandbox").iterdir()):
        projection,_=collect(case)
        print(json.dumps(projection,indent=2))
    verify(root,freeze)
