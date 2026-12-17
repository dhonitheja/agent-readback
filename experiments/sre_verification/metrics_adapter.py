"""Explicit normalized metric CSV contract; no implicit units or time aggregation."""
import csv
from decimal import Decimal, InvalidOperation
from claims import Verdict

def verify_metric(claim, path):
    def result(verdict, evidence=()):
        return {"verdict": verdict, "evidence": list(evidence)}
    if claim.kind != "MetricSeries" or claim.predicate != "sample_equals":
        return result(Verdict.NOT_VERIFIABLE)
    if claim.uid or claim.container or not path.is_file() or claim.time_scope == "snapshot":
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    # Native wide CSV supports raw cells only; physical units are not inferred.
    if claim.namespace == "capture":
        return verify_wide(claim, path)
    # expected format: numeric value followed by explicit unit.
    try:
        number, unit = claim.expected.split()
        expected = Decimal(number)
        if not expected.is_finite():
            raise ValueError()
    except (AttributeError, ValueError, InvalidOperation):
        raise ValueError("Expected metric value and unit")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"namespace", "series", "timestamp", "value", "unit"} <= set(reader.fieldnames or []):
            return result(Verdict.INSUFFICIENT_TELEMETRY)
        matches = [(reader.line_num, row) for row in reader
                   if (row["namespace"], row["series"], row["timestamp"], row["unit"])
                   == (claim.namespace, claim.name, claim.time_scope, unit)]
    if len(matches) != 1:
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    line, row = matches[0]
    try:
        observed = Decimal(row["value"])
        if not observed.is_finite():
            raise ValueError()
    except (TypeError, ValueError, InvalidOperation):
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    return result(Verdict.VERIFIED if observed == expected else Verdict.CONTRADICTED,
                  [{"file": "metrics.csv", "line": line, "value": str(observed), "unit": unit}])

def verify_wide(claim, path):
    def result(verdict, evidence=()):
        return {"verdict": verdict, "evidence": list(evidence)}
    try:
        number, unit = claim.expected.split()
        expected = Decimal(number)
        if unit != "raw" or not expected.is_finite():
            return result(Verdict.INSUFFICIENT_TELEMETRY)
    except (AttributeError, ValueError, InvalidOperation):
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        if fields.count("time") != 1 or fields.count(claim.name) != 1 or claim.name == "time":
            return result(Verdict.INSUFFICIENT_TELEMETRY)
        matches = [(reader.line_num, row[claim.name]) for row in reader
                   if row["time"] == claim.time_scope]
    if len(matches) != 1:
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    line, raw = matches[0]
    try:
        observed = Decimal(raw)
        if not observed.is_finite():
            raise ValueError()
    except (TypeError, ValueError, InvalidOperation):
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    return result(Verdict.VERIFIED if observed == expected else Verdict.CONTRADICTED,
                  [{"file": "metrics.csv", "line": line, "column": claim.name,
                    "timestamp": claim.time_scope, "value": str(observed), "unit": "raw"}])
