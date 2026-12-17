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

def evaluate(directory, claims):
    directory = Path(directory)
    check(directory)
    document = json.loads((directory / "k8s_states.json").read_text(encoding="utf-8"))
    captured = isinstance(document, dict) and any(k.startswith("kubectl ") for k in document)
    snapshot = resources(document) if not captured else None
    return [{"claim": asdict(c), "result": verify_text(c, document) if captured
             else asdict(verify(c, snapshot))} for c in claims]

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
