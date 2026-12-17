"""Offline request rehearsal. No transport, credentials or provider SDK."""
import hashlib
import json
import time
from pathlib import Path
from signed_authorization import canonical, seal, unseal, verified_payload
from provider_boundary import maximum_cost, Price

def digest(data):
    return hashlib.sha256(data).hexdigest()

def envelope(model,prompt,data,output_bound):
    if not isinstance(model,str) or not model.strip() or not isinstance(prompt,str) or not prompt.strip():
        raise ValueError("Explicit model and prompt required")
    if type(output_bound) is not int or not 1<=output_bound<=4096:
        raise ValueError("Invalid output bound")
    if not isinstance(data,bytes) or len(data)>262144 or len(prompt.encode())>32768:
        raise ValueError("Request too large")
    return canonical({"model":model,"prompt":prompt,"payload":json.loads(data),"max_output_tokens":output_bound})

def approve_request(request,approval,key,ttl=900):
    if type(ttl) is not int or not 1<=ttl<=3600: raise ValueError("Invalid TTL")
    now=int(time.time())
    return seal({"request_sha256":digest(request),"approval_sha256":digest(canonical(approval)),
                 "issued":now,"expires":now+ttl},key,"exact-request-v1")

def rehearse(*,case,audit,manifest,approval,integrity_key,approval_key,model,prompt,
             output_bound,request_approval,ledger,audit_dir):
    data=verified_payload(case,audit,manifest,approval,integrity_key,approval_key,model)
    request=envelope(model,prompt,data,output_bound)
    body=unseal(request_approval,approval_key,"exact-request-v1")
    now=int(time.time())
    if not body["issued"]<=now<body["expires"] or body["expires"]-body["issued"]>3600:
        raise PermissionError("Request authorization expired")
    if body["request_sha256"]!=digest(request) or body["approval_sha256"]!=digest(canonical(approval)):
        raise PermissionError("Request authorization mismatch")
    request_id=digest(canonical(request_approval))
    # Fixed synthetic price, not a provider quote or real token estimate.
    cost=maximum_cost(len(request),output_bound,Price(5_000_000,20_000_000))
    audit_dir=Path(audit_dir)
    audit_dir.mkdir(parents=True,exist_ok=True)
    path=audit_dir/(request_id+".json")
    with path.open("x",encoding="utf-8") as f:
        json.dump({"request_id":request_id,"request_sha256":digest(request),"model":model,
                   "reserved_microdollars":cost,"mode":"offline","status":"intent"},f)
    total=ledger.reserve(request_id,cost)
    response=canonical({"status":"mock_only","external_calls":0})
    result={"request_id":request_id,"request_sha256":digest(request),"response_sha256":digest(response),
            "reserved_microdollars":cost,"total_reserved_microdollars":total,
            "actual_provider_usage":None,"external_calls":0,"mode":"offline"}
    with path.with_suffix(".result.json").open("x",encoding="utf-8") as f:
        json.dump(result,f)
    return result
