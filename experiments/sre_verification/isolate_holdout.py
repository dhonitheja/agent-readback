"""Host-only migration; never opens held-out telemetry contents."""
import argparse
import json
import re
from pathlib import Path
from datetime import datetime, timezone

def isolate(root):
    root=Path(root).resolve()
    rows=json.loads((root/"vault"/"pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    dev={r["opaque_id"] for r in rows if r["split"]=="development"}
    held={r["opaque_id"] for r in rows if r["split"]=="held_out"}
    if len(rows)!=10 or len(dev)!=3 or len(held)!=7 or dev & held or any(not re.fullmatch("[0-9a-f]{64}",k) for k in dev|held):
        raise ValueError("Invalid pilot split")
    source=root/"sandbox"
    dest=root/"vault"/"heldout_captures"
    if source.is_symlink() or dest.is_symlink(): raise ValueError("Linked directories forbidden")
    dest.mkdir(exist_ok=True)
    active={p.name for p in source.iterdir()}
    sealed={p.name for p in dest.iterdir()}
    if not dev<=active or active-dev-held or sealed-held or (active & sealed) or (active|sealed)!=dev|held:
        raise ValueError("Unexpected split layout; no moves performed")
    for k in active|sealed:
        item=(source if k in active else dest)/k
        if item.is_symlink() or not item.is_dir(): raise ValueError("Invalid case directory")
    for k in sorted(held & active):
        (source/k).rename(dest/k)
    if {p.name for p in source.iterdir()}!=dev or {p.name for p in dest.iterdir()}!=held:
        raise RuntimeError("Isolation incomplete")
    with (root/"vault"/"isolation_events.jsonl").open("a",encoding="utf-8") as f:
        f.write(json.dumps({"event":"heldout_isolated","utc":datetime.now(timezone.utc).isoformat(),"development":3,"held_out":7})+"\n")
    return {"development":3,"held_out":7,"heldout_contents_read":False}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",default="data")
    args=parser.parse_args()
    print(json.dumps(isolate(args.root)))
