"""Offline development-only mock pipeline. No external model access."""
import json
from pathlib import Path
from collections import Counter
from secure_gateway import payload
from entity_mapping import mapping
from investigator import investigate
from claim_extractor import extract
from report import evaluate

def run(case):
    case=Path(case)
    projected=json.loads(payload(case))
    document=json.loads((case/"k8s_states.json").read_text(encoding="utf-8"))
    report=investigate(projected)
    claims=extract(report,mapping(document))
    results=evaluate(case,claims)
    return {"mode":"mock","summary":report["summary"],"results":results}

def verdict_counts(output):
    return Counter(x["result"]["verdict"] for x in output["results"])

def main():
    root=Path("data")
    rows=json.loads((root/"vault"/"pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    dev=[r for r in rows if r["split"]=="development"]
    if len(dev)!=3: raise ValueError("Expected three development cases")
    for i,r in enumerate(dev,1):
        key=r["opaque_id"]
        if len(key)!=64 or any(c not in "0123456789abcdef" for c in key): raise ValueError("Invalid case")
        output=run(root/"sandbox"/key)
        counts=verdict_counts(output)
        print("Development case",i,dict(counts))
        if not counts or set(counts)!={"VERIFIED"}: raise RuntimeError("Mock regression failed")
if __name__=="__main__": main()
