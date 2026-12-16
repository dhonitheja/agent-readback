"""Day-one raw telemetry staging. No model calls."""
import argparse
import hashlib
import hmac
import json
from pathlib import Path
import shutil
import tempfile

REQUIRED = {"k8s_states.json", "logs.json", "alert.json"}
ALLOWED = REQUIRED | {"metrics.csv"}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def stage(source, destination, case_key, salt):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if not salt or source == destination or source in destination.parents or destination in source.parents:
        raise ValueError("Separate source and destination and nonempty salt required")
    opaque = hmac.new(salt, case_key.encode(), hashlib.sha256).hexdigest()
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / opaque
    if target.exists():
        raise FileExistsError(target)
    raw = source / "raw_data"
    if raw.is_symlink() or not raw.is_dir():
        raise ValueError("Invalid raw_data directory")
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        work = Path(tmp) / opaque
        work.mkdir()
        for name in sorted(ALLOWED):
            item = raw / name
            if item.is_symlink():
                raise ValueError("Symlink rejected")
            if not item.exists() and name not in REQUIRED:
                continue
            if not item.is_file():
                raise ValueError("Missing or invalid telemetry: " + name)
            shutil.copyfile(item, work / name)
        manifest = {name: digest(work / name) for name in sorted(ALLOWED) if (work / name).exists()}
        (work / "manifest.json").write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
        check(work)
        work.rename(target)
    return target

def check(root):
    root = Path(root)
    entries = {p.name for p in root.iterdir()}
    if not REQUIRED | {"manifest.json"} <= entries or entries - ALLOWED - {"manifest.json"}:
        raise ValueError("Unexpected or missing sandbox files")
    for p in root.iterdir():
        if p.is_symlink() or not p.is_file():
            raise ValueError("Nonregular sandbox entry")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if set(manifest) != entries - {"manifest.json"}:
        raise ValueError("Manifest mismatch")
    for name, expected in manifest.items():
        if digest(root / name) != expected:
            raise ValueError("Hash mismatch")
        if name.endswith(".json"):
            json.loads((root / name).read_text(encoding="utf-8"))
    return manifest

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["check"])
    parser.add_argument("root")
    args = parser.parse_args()
    print(json.dumps(check(args.root), sort_keys=True))
