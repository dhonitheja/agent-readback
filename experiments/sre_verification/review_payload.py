"""Host-only review and explicit approval of a development payload."""
import argparse
import hashlib
import json
from pathlib import Path
from secure_gateway import payload
from approval_gate import fingerprint

def main():
    p=argparse.ArgumentParser()
    p.add_argument("case",type=int,choices=[1,2,3])
    p.add_argument("--approve",action="store_true")
    p.add_argument("--reviewer")
    args=p.parse_args()
    root=Path("data")
    vault=root/"vault"
    rows=json.loads((vault/"pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    dev=[r for r in rows if r["split"]=="development"]
    if len(dev)!=3: raise ValueError("Expected three development cases")
    key=dev[args.case-1]["opaque_id"]
    if len(key)!=64 or any(c not in "0123456789abcdef" for c in key): raise ValueError("Invalid case")
    case=root/"sandbox"/key
    audit=vault/"audit_findings.json"
    before=fingerprint(case,audit)
    data=payload(case)
    digest=hashlib.sha256(data).hexdigest()
    print(data.decode("utf-8"))
    print("Payload SHA256:",digest)
    if not args.approve: return
    raise PermissionError("Legacy unsigned approvals disabled; signed host workflow required")

if __name__=="__main__": main()
