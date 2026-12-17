"""Host-only development smoke test; never sends telemetry to a model.
Self-consistency checks are not independent accuracy measurements.
"""
import json
from pathlib import Path
from collections import Counter
from claims import Claim
from kubectl_parser import parse
from report import evaluate
from sandbox import check

def main():
    root = Path("data")
    manifest = json.loads((root / "vault/pilot_manifest.json").read_text(encoding="utf-8"))
    cases = [r for r in manifest["cases"] if r["split"] == "development"]
    if len(cases) != 3:
        raise ValueError("Expected exactly three development cases")
    for index, row in enumerate(cases, 1):
        opaque = row["opaque_id"]
        if len(opaque) != 64 or any(c not in "0123456789abcdef" for c in opaque):
            raise ValueError("Invalid opaque ID")
        path = root / "sandbox" / opaque
        check(path)
        doc = json.loads((path / "k8s_states.json").read_text(encoding="utf-8"))
        observations = parse(doc)
        grouped = {}
        for o in observations:
            grouped.setdefault((o.namespace, o.name, o.predicate, o.container), set()).add(o.value)
        claims = [Claim(ns, "Pod", name, pred, next(iter(values)), container=container)
                  for (ns, name, pred, container), values in grouped.items() if len(values) == 1][:20]
        results = evaluate(path, claims)
        print(json.dumps({"development_case": index, "observations": len(observations),
                          "unique_claim_keys": len(grouped), "conflicting_keys": sum(len(v)>1 for v in grouped.values()),
                          "smoke_verdicts": dict(Counter(r["result"]["verdict"] for r in results))}))
        if not results or any(r["result"]["verdict"] != "VERIFIED" for r in results):
            raise RuntimeError("Development smoke check failed")

if __name__ == "__main__":
    main()
