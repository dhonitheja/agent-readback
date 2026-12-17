"""Offline claim CLI; no model calls or vault access."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from claims import Claim
from sandbox import check
from telemetry import resources
from verifier import verify
from text_verifier import verify_text
from log_adapter import verify_log
from metrics_adapter import verify_metric

def evaluate(directory, claims):
    directory = Path(directory)
    check(directory)
    document = json.loads((directory / "k8s_states.json").read_text(encoding="utf-8"))
    logs = json.loads((directory / "logs.json").read_text(encoding="utf-8"))
    captured = isinstance(document, dict) and any(k.startswith("kubectl ") for k in document)
    snapshot = resources(document) if not captured else None
    def route(c):
        if c.kind == "LogStream":
            return verify_log(c, logs)
        if c.kind == "MetricSeries":
            return verify_metric(c, directory / "metrics.csv")
        return verify_text(c, document) if captured else asdict(verify(c, snapshot))
    return [{"claim": asdict(c), "result": route(c)} for c in claims]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case", type=Path)
    parser.add_argument("claims", type=Path)
    args = parser.parse_args()
    raw = json.loads(args.claims.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        parser.error("Claims must be a JSON array")
    print(json.dumps(evaluate(args.case, [Claim(**row) for row in raw]), indent=2))

if __name__ == "__main__":
    main()
