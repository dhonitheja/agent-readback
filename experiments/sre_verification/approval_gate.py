"""Host-side manual approval record bound to exact audited bytes.
Not an authorization boundary by itself; future model launcher must call require_approval.
"""
import hashlib
import json
from pathlib import Path
from sandbox import check

def fingerprint(case, audit):
    check(case)
    return {"case": case.name, "files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(case.iterdir()) if p.is_file()},
            "audit_sha256": hashlib.sha256(audit.read_bytes()).hexdigest()}

def require_approval(case, audit, record):
    case, audit, record = map(Path, (case, audit, record))
    if not record.is_file():
        raise PermissionError("Manual approval missing")
    approved = json.loads(record.read_text(encoding="utf-8"))
    if approved.get("decision") != "approved" or not str(approved.get("reviewer", "")).strip():
        raise PermissionError("Manual approval required")
    if approved.get("fingerprint") != fingerprint(case, audit):
        raise PermissionError("Approval stale or mismatched")
    return True
