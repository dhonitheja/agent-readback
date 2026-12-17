"""Offline claim CLI; no model calls or vault access."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from claims import Claim, Verdict
from sandbox import check
from telemetry import resources
from verifier import verify
from text_verifier import verify_text
from log_adapter import verify_log
from metrics_adapter import verify_metric
from config_verifier import verify_config
from ownership_verifier import verify_ownership
from text_ownership import parse_owners, verify_name_ownership
from yaml_parser import parse_yaml_captures

def evaluate(directory, claims):
    directory = Path(directory)
    check(directory)
    document = json.loads((directory / "k8s_states.json").read_text(encoding="utf-8"))
    logs = json.loads((directory / "logs.json").read_text(encoding="utf-8"))
    captured = isinstance(document, dict) and any(k.startswith("kubectl ") for k in document)
    snapshot = resources(document) if not captured else None
    config = None
    owners = None
    def route(c):
        nonlocal config, owners
        if c.time_scope != 'snapshot' and c.kind != 'MetricSeries':
            return {'verdict': Verdict.INSUFFICIENT_TELEMETRY, 'evidence': [], 'reason': 'Capture does not establish requested time scope'}
        if c.kind == 'Deployment' and c.predicate == 'owns_pod_by_name':
            if owners is None:
                owners = parse_owners(document) if captured else {}
            result = verify_name_ownership(c, owners)
            if result['verdict'] in (Verdict.VERIFIED, Verdict.CONTRADICTED):
                result['name_consistency'] = result['verdict'].value
                result['verdict'] = Verdict.INSUFFICIENT_TELEMETRY
                result['reason'] = 'Name-backed relationship lacks UID evidence'
            return result
        if (c.kind, c.predicate) in {('Service','selects_pod'), ('Deployment','owns_pod')}:
            if config is None:
                config = list(parse_yaml_captures(document)) if captured else []
            return verify_ownership(c, config) if c.kind == 'Deployment' else verify_config(c, config)
        if c.kind == "LogStream":
            return verify_log(c, logs)
        if c.kind == "MetricSeries":
            return verify_metric(c, directory / "metrics.csv")
        return verify_text(c, document) if captured else asdict(verify(c, snapshot))
    results=[]
    for c in claims:
        result=route(c)
        result["scope"]="metric_sample" if c.kind=="MetricSeries" else "at_capture"
        result["observed_at"]=None
        result["capture_time_status"]="not_established"
        results.append({"claim":asdict(c),"result":result})
    return results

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
