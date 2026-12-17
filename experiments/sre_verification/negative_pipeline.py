"""Development-only generated positive and negative controls."""
import json
from pathlib import Path
from collections import Counter
from secure_gateway import payload,NUMERIC
from entity_mapping import mapping
from claim_extractor import extract
from report import evaluate
from incident_report import write_report

def run_controls(case):
    case=Path(case)
    projected=json.loads(payload(case))
    doc=json.loads((case/"k8s_states.json").read_text(encoding="utf-8"))
    groups={}
    for row in projected["observations"]:
        if row["predicate"] in NUMERIC:
            groups.setdefault((row["entity"],row["predicate"]),[]).append(row)
    rows=[]
    for group in groups.values():
        if len(group)!=1 or group[0]["value"]>=1000000: continue
        row=group[0]
        rows.extend([row,dict(row,value=row["value"]+1)])
        if len(rows)>=20: break
    if not rows: raise ValueError("No eligible controls")
    results=evaluate(case,extract({"claims":rows},mapping(doc)))
    expected=["VERIFIED","CONTRADICTED"]*(len(rows)//2)
    return {"mode":"generated-controls","results":results,"expected":expected}

def main():
    root=Path("data")
    manifest=json.loads((root/"vault"/"pilot_manifest.json").read_text(encoding="utf-8"))
    dev=[r for r in manifest["cases"] if r["split"]=="development"]
    if len(dev)!=3: raise ValueError("Expected three development cases")
    for i,r in enumerate(dev,1):
        key=r["opaque_id"]
        if len(key)!=64 or any(c not in "0123456789abcdef" for c in key): raise ValueError("Invalid case")
        output=run_controls(root/"sandbox"/key)
        actual=[getattr(x["result"]["verdict"],"value",x["result"]["verdict"]) for x in output["results"]]
        write_report(output,root/"reports"/("case-"+str(i)))
        print("Development case",i,dict(Counter(actual)))
        if actual!=output["expected"]: raise RuntimeError("Control mismatch")
if __name__=="__main__": main()
