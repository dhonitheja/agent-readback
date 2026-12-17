"""Development-only resource counts, no resource contents."""
import json
from collections import Counter
from pathlib import Path
from sandbox import check
from yaml_parser import parse_yaml_captures

def main():
    root=Path("data")
    rows=json.loads((root/"vault/pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    cases=[r for r in rows if r["split"]=="development"]
    if len(cases)!=3: raise ValueError("Expected three development cases")
    for i,r in enumerate(cases,1):
        key=r["opaque_id"]
        if len(key)!=64 or any(c not in "0123456789abcdef" for c in key): raise ValueError("Invalid ID")
        p=root/"sandbox"/key
        check(p)
        doc=json.loads((p/"k8s_states.json").read_text(encoding="utf-8"))
        counts=Counter(c["resource"]["kind"] for c in parse_yaml_captures(doc))
        print(json.dumps({"case":i,"resource_counts":counts}))
if __name__=="__main__": main()
