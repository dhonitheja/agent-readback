"""Offline schema inspection. Output structural counts only, never labels or values."""
import argparse
import json
from collections import Counter
from pathlib import Path
from sandbox import check
from telemetry import resources

def describe(value):
    if isinstance(value, dict):
        return {"type": "object", "size": len(value),
                "child_types": dict(Counter(type(v).__name__ for v in value.values()))}
    if isinstance(value, list):
        return {"type": "array", "size": len(value),
                "child_types": dict(Counter(type(v).__name__ for v in value))}
    return {"type": type(value).__name__}

def inspect_case(path):
    check(path)
    result = {}
    for name in ("k8s_states.json", "logs.json", "alert.json"):
        doc = json.loads((path / name).read_text(encoding="utf-8"))
        result[name] = describe(doc)
        if name == "k8s_states.json":
            result[name]["recognized_resources"] = len(resources(doc))
            result[name]["known_wrapper_keys"] = sorted(set(doc) & {"items", "pods", "deployments", "services", "events", "nodes", "endpoints", "resources"}) if isinstance(doc, dict) else []
    result["metrics_present"] = (path / "metrics.csv").is_file()
    return result

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sandbox", type=Path)
    args = parser.parse_args()
    print(json.dumps([inspect_case(p) for p in sorted(args.sandbox.iterdir()) if p.is_dir()], indent=2))
