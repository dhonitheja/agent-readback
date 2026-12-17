"""Development-only native adapter self-consistency checks; not accuracy evaluation."""
import csv
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from claims import Claim, Verdict
from report import evaluate

def main():
    root = Path("data")
    manifest = json.loads((root / "vault/pilot_manifest.json").read_text(encoding="utf-8"))
    cases = [r for r in manifest["cases"] if r["split"] == "development"]
    if len(cases) != 3:
        raise ValueError("Expected three development cases")
    for i, row in enumerate(cases, 1):
        key = row["opaque_id"]
        if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
            raise ValueError("Invalid opaque ID")
        p = root / "sandbox" / key
        from sandbox import check
        check(p)
        logs = json.loads((p / "logs.json").read_text(encoding="utf-8"))
        claims = []
        for name, value in logs.items():
            entries = [value] if isinstance(value, str) else value
            if not isinstance(entries, list):
                continue
            literal = next((line.strip() for entry in entries if isinstance(entry, str)
                            for line in entry.splitlines() if 8 <= len(line.strip()) <= 512), None)
            if literal:
                claims.append(Claim("capture", "LogStream", name, "log_contains", literal))
            if len(claims) == 5:
                break
        metric_count = 0
        if (p / "metrics.csv").is_file():
            with (p / "metrics.csv").open(encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                for name in reader.fieldnames or []:
                    if name == "time" or not rows:
                        continue
                    row = rows[0]
                    try:
                        value = Decimal(row[name])
                        if not value.is_finite():
                            continue
                    except (InvalidOperation, TypeError):
                        continue
                    if sum(r["time"] == row["time"] for r in rows) != 1:
                        continue
                    claims.append(Claim("capture", "MetricSeries", name, "sample_equals", str(value)+" raw", time_scope=row["time"]))
                    metric_count += 1
                    if metric_count == 5:
                        break
        results = evaluate(p, claims)
        passed = sum(r["result"]["verdict"] == (Verdict.LITERAL_PRESENT if r["claim"]["kind"] == "LogStream" else Verdict.VERIFIED) for r in results)
        print(json.dumps({"case": i, "log_claims": len(claims)-metric_count, "metric_claims": metric_count, "matched_expected_verdict": passed}))
        if not claims or passed != len(claims):
            raise RuntimeError("Native smoke failed")

if __name__ == "__main__":
    main()
