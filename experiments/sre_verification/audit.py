"""Host-only leakage triage. Hits require review, not automatic deletion."""
import argparse
import json
import re
from pathlib import Path
from sandbox import check

LABEL_KEYS = {"root_cause", "fault_object", "fault_taxonomy", "golden_trajectory", "milestone", "ground_truth"}

def normalize(value):
    return " ".join(re.findall(r"[a-z0-9]+", str(value).lower()))

def scan(root, rows):
    check(root)
    labels = {normalize(row.get(key, "")) for row in rows for key in ("root_cause", "fault_object", "fault_taxonomy")}
    labels.discard("")
    findings = []
    for path in sorted(Path(root).iterdir()):
        if path.name == "manifest.json":
            continue
        content = path.read_text(encoding="utf-8")
        normalized = " " + normalize(content) + " "
        for label in sorted(labels):
            if " " + label + " " in normalized:
                findings.append({"file": path.name, "type": "label_overlap", "term": label})
        if path.suffix == ".json":
            def walk(obj, locator=""):
                if isinstance(obj, dict):
                    for key, value in obj.items():
                        loc = locator + "/" + key.replace("~", "~0").replace("/", "~1")
                        if key.lower() in LABEL_KEYS:
                            findings.append({"file": path.name, "type": "label_field", "locator": loc})
                        walk(value, loc)
                elif isinstance(obj, list):
                    for i, value in enumerate(obj):
                        walk(value, locator + "/" + str(i))
            walk(json.loads(content))
    return findings

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    vault = args.root / "vault"
    rows = [json.loads(line) for line in (vault / "index.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    report = {p.name: scan(p, rows) for p in sorted((args.root / "sandbox").iterdir())}
    (vault / "audit_findings.json").write_text(json.dumps(report, indent=2))
    print("Audit findings saved in vault. Manual review required; tool caches not cleared.")
