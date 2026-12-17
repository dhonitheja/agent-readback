"""Development-only schema diagnostics. No raw log messages or metric values."""
import csv
import json
from collections import Counter
from pathlib import Path
from sandbox import check

def main():
    root = Path("data")
    manifest = json.loads((root / "vault/pilot_manifest.json").read_text(encoding="utf-8"))
    cases = [r for r in manifest["cases"] if r["split"] == "development"]
    if len(cases) != 3:
        raise ValueError("Expected three development cases")
    for i, row in enumerate(cases, 1):
        opaque = row["opaque_id"]
        if len(opaque) != 64 or any(c not in "0123456789abcdef" for c in opaque):
            raise ValueError("Invalid opaque ID")
        path = root / "sandbox" / opaque
        check(path)
        logs = json.loads((path / "logs.json").read_text(encoding="utf-8"))
        info = {"case": i, "log_key_shapes": dict(Counter(
            "kubectl" if k.startswith("kubectl ") else "slash" if "/" in k else "other"
            for k in logs)), "list_item_types": dict(Counter(type(x).__name__
            for v in logs.values() if isinstance(v, list) for x in v))}
        metrics = path / "metrics.csv"
        if metrics.is_file():
            with metrics.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f)
                header = next(reader, [])
                allowed = {"namespace", "series", "timestamp", "value", "unit", "metric", "pod", "container", "time", "name", "job", "instance"}
                info["metric_columns"] = [h if h in allowed else "<other>" for h in header]
                info["metric_rows"] = sum(1 for _ in reader)
        print(json.dumps(info))

if __name__ == "__main__":
    main()
