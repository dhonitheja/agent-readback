"""Offline structured-claim CLI. No model calls or vault access."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from claims import Claim
from telemetry import load_snapshot
from verifier import verify

def evaluate(directory, claims):
    snapshot = load_snapshot(directory)
    return [{"claim": asdict(claim), "result": asdict(verify(claim, snapshot))}
            for claim in claims]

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
