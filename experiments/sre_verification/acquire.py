"""Host-only selective acquisition. Never mount this module or its output vault."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from sandbox import stage

REPO = "LLM4Ops/Cloud-OpsBench"
STRATA = [
    ("boutique", "admission"), ("boutique", "scheduling"),
    ("boutique", "startup"), ("boutique", "runtime"),
    ("boutique", "service"), ("boutique", "performance"),
    ("boutique", "infrastructure"), ("trainticket", "startup"),
    ("trainticket", "service"), ("trainticket", "performance"),
]
DEV = {0, 5, 7}

def select(rows):
    selected = []
    for system, category in STRATA:
        candidates = [r for r in rows if r["system"] == system and r["category"] == category]
        if not candidates:
            raise ValueError(f"Missing stratum: {system}/{category}; inspect index before changing protocol")
        row = min(candidates, key=lambda r: r["case_key"])
        if not re.fullmatch(r"[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+", row["case_key"]):
            raise ValueError("Unsafe case key")
        if row["case_key"].split("/")[:2] != [system, category]:
            raise ValueError("Inconsistent case key")
        selected.append(row)
    return selected

def main():
    from huggingface_hub import HfApi, snapshot_download
    import secrets
    parser = argparse.ArgumentParser()
    parser.add_argument("--revision", default="6318b7dc500447628d4f4987c0a1685e36ff4b3f")
    parser.add_argument("--root", type=Path, default=Path("data"))
    args = parser.parse_args()
    root = args.root.resolve()
    if root.exists():
        raise FileExistsError("Use a fresh data directory; do not overwrite a pilot")
    revision = HfApi().dataset_info(REPO, revision=args.revision).sha
    if not revision or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected immutable dataset commit")
    vault = root / "vault"
    snapshot_download(REPO, repo_type="dataset", revision=revision,
                      allow_patterns=["index.jsonl", "release.json", "manifest.json"], local_dir=vault)
    rows = [json.loads(line) for line in (vault / "index.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    selected = select(rows)
    patterns = []
    for row in selected:
        prefix = "benchmark/" + row["case_key"] + "/"
        if row["metadata_path"] != prefix + "metadata.json":
            raise ValueError("Unexpected metadata path; stop for review")
        patterns.extend(prefix + "raw_data/" + name for name in
                        ("alert.json", "k8s_states.json", "logs.json", "metrics.csv"))
        patterns.append(prefix + "metadata.json")
        if row["tool_cache_path"] != prefix + "tool_cache.json":
            raise ValueError("Unexpected cache path; stop for review")
        patterns.append(prefix + "tool_cache.json")
    snapshot_download(REPO, repo_type="dataset", revision=revision,
                      allow_patterns=patterns, local_dir=vault)
    salt = secrets.token_bytes(32)
    (vault / "salt.hex").write_text(salt.hex())
    records = []
    for i, row in enumerate(selected):
        source = vault / "benchmark" / row["case_key"]
        if row["category"] == "performance" and not (source / "raw_data/metrics.csv").is_file():
            raise ValueError("Performance case lacks metrics; stop for protocol review")
        target = stage(source, root / "sandbox", row["case_key"], salt)
        records.append({"case_key": row["case_key"], "opaque_id": target.name,
                        "split": "development" if i in DEV else "held_out",
                        "files": json.loads((target / "manifest.json").read_text())})
    (vault / "pilot_manifest.json").write_text(json.dumps({"revision": revision, "cases": records}, indent=2))
    from isolate_holdout import isolate
    isolate(root)
    print("Staged ten cases; NOT cleared for model use. Audit telemetry and caches first.")

if __name__ == "__main__":
    main()
