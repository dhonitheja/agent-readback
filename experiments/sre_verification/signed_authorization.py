"""Host trust boundary. Keys must be kept outside telemetry and model processes."""
import hashlib
import hmac
import json
import time
from pathlib import Path
from approval_gate import fingerprint
from secure_gateway import payload

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def seal(body,key,domain):
    if not isinstance(key,bytes) or len(key)<32: raise ValueError("Require independent 256-bit host key")
    return {"body":body,"mac":hmac.new(key,domain.encode()+b"\x00"+canonical(body),hashlib.sha256).hexdigest()}

def unseal(record,key,domain):
    if not isinstance(record,dict) or set(record)!={"body","mac"}: raise PermissionError("Invalid signed record")
    expected=seal(record["body"],key,domain)["mac"]
    if not isinstance(record["mac"],str) or not hmac.compare_digest(expected,record["mac"]):
        raise PermissionError("Invalid authentication")
    return record["body"]

def attest(case,audit,key):
    return seal(fingerprint(Path(case),Path(audit)),key,"telemetry-v1")

def finding_ids(case,audit):
    report=json.loads(Path(audit).read_text(encoding="utf-8"))
    rows=report[Path(case).name]
    if not isinstance(rows,list): raise ValueError("Invalid audit")
    return {hashlib.sha256(canonical(row)).hexdigest() for row in rows}

def authorize(case,audit,manifest,integrity_key,approval_key,reviewer,model,resolutions,ttl=3600):
    if integrity_key==approval_key: raise ValueError("Separate keys required")
    fp=unseal(manifest,integrity_key,"telemetry-v1")
    if fp!=fingerprint(Path(case),Path(audit)): raise PermissionError("Telemetry changed")
    if not reviewer.strip() or not model.strip() or type(ttl) is not int or not 0<ttl<=86400: raise ValueError("Invalid approval")
    if set(resolutions)!=finding_ids(case,audit) or any(not isinstance(v,str) or not v.strip() for v in resolutions.values()):
        raise PermissionError("Every audit finding requires explicit review")
    now=int(time.time())
    return seal({"fingerprint":fp,"payload_sha256":hashlib.sha256(payload(case)).hexdigest(),"reviewer":reviewer,"model":model,"issued":now,"expires":now+ttl,"resolutions":resolutions},approval_key,"approval-v1")

def verified_payload(case,audit,manifest,approval,integrity_key,approval_key,model):
    if integrity_key==approval_key: raise PermissionError("Separate keys required")
    fp=unseal(manifest,integrity_key,"telemetry-v1")
    body=unseal(approval,approval_key,"approval-v1")
    now=int(time.time())
    if not body["issued"]<=now<body["expires"] or body["expires"]-body["issued"]>86400 or body["model"]!=model:
        raise PermissionError("Expired or wrong model approval")
    if fp!=body["fingerprint"] or fp!=fingerprint(Path(case),Path(audit)):
        raise PermissionError("Telemetry changed")
    if set(body["resolutions"])!=finding_ids(case,audit): raise PermissionError("Audit incomplete")
    data=payload(case)
    if hashlib.sha256(data).hexdigest()!=body["payload_sha256"] or fp!=fingerprint(Path(case),Path(audit)):
        raise PermissionError("Payload changed")
    return data
