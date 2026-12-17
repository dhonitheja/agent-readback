"""Public-key-only offline gateway. No live transport."""
import re
import json
import hashlib
from public_authorization import canonical,verify_chain
from provider_boundary import maximum_cost,Price
from secure_gateway import ENUMS,NUMERIC

PROMPT="Report only the supplied observations using entity aliases. Do not infer root cause."

def restricted_payload(data):
    obj=json.loads(data)
    if not isinstance(obj,dict) or set(obj)!={"schema","observations"} or obj["schema"]!="restricted-observations-v1" or not isinstance(obj["observations"],list):
        raise PermissionError("Invalid external payload")
    if len(obj["observations"])>1000: raise PermissionError("Too many observations")
    for row in obj["observations"]:
        if not isinstance(row,dict) or set(row)!={"entity","predicate","value"}: raise PermissionError("Invalid observation")
        e,p,v=row["entity"],row["predicate"],row["value"]
        if not isinstance(e,str) or not re.fullmatch(r"entity_[1-9][0-9]{0,5}",e) or not isinstance(p,str):
            raise PermissionError("Invalid alias or predicate")
        if p in NUMERIC and type(v) is int and 0<=v<=1000000: continue
        if p in ENUMS and isinstance(v,str) and v in ENUMS[p]: continue
        raise PermissionError("Unapproved observation")
    return canonical(obj)

def build_request(data,model,output_bound):
    if model!="mock-v2" or type(output_bound) is not int or not 1<=output_bound<=4096:
        raise PermissionError("Only offline model supported")
    return canonical({"model":model,"prompt":PROMPT,"payload":json.loads(restricted_payload(data)),"max_output_tokens":output_bound})

def rehearse(*,data,telemetry_attestation,records,keys,ledger,output_bound=512):
    payload=restricted_payload(data)
    request=build_request(payload,"mock-v2",output_bound)
    verify_chain(records,keys,request,telemetry_attestation,payload,"mock-v2")
    request_id=hashlib.sha256(canonical(records["request-v2"])).hexdigest()
    cost=maximum_cost(len(request),output_bound,Price(5_000_000,20_000_000))
    total=ledger.reserve(request_id,cost)
    return {"mode":"offline","external_calls":0,"request_id":request_id,"reserved_microdollars":total}
