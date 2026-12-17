"""Generated negative controls, not independent benchmark accuracy."""
import json
from pathlib import Path
from collections import Counter
from claims import Claim, Verdict
from kubectl_parser import parse
from report import evaluate
from sandbox import check

def main():
    root = Path("data")
    manifest = json.loads((root/"vault/pilot_manifest.json").read_text(encoding="utf-8"))
    cases = [r for r in manifest["cases"] if r["split"] == "development"]
    if len(cases) != 3:
        raise ValueError("Expected three development cases")
    for i, row in enumerate(cases, 1):
        key = row["opaque_id"]
        if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
            raise ValueError("Invalid opaque ID")
        path = root/"sandbox"/key
        check(path)
        doc = json.loads((path/"k8s_states.json").read_text(encoding="utf-8"))
        groups = {}
        for o in parse(doc):
            if o.predicate == "pod_restart_count" and type(o.value) is int:
                groups.setdefault((o.namespace,o.name),set()).add(o.value)
        claims = [Claim(ns,"Pod",name,"pod_restart_count",next(iter(values))+1)
                  for (ns,name),values in groups.items() if len(values)==1][:20]
        if not claims:
            raise RuntimeError("No negative controls available")
        results = evaluate(path,claims)
        counts = Counter(r["result"]["verdict"] for r in results)
        print(json.dumps({"case":i,"negative_controls":len(claims),"verdicts":counts}))
        if counts[Verdict.CONTRADICTED] != len(claims):
            raise RuntimeError("Negative control regression")
if __name__ == "__main__":
    main()
