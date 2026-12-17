"""Ed25519 verification only; private keys belong to the host signer."""
import json
import time
import hashlib
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

DOMAINS=("telemetry-v2","payload-v2","request-v2")

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def message(domain,body):
    if domain not in DOMAINS: raise ValueError("Unknown domain")
    return domain.encode()+b"\x00"+canonical(body)

def verify(record,public_key,domain):
    try:
        if set(record)!={"body","signature"}: raise ValueError("Invalid envelope")
        Ed25519PublicKey.from_public_bytes(public_key).verify(bytes.fromhex(record["signature"]),message(domain,record["body"]))
        return record["body"]
    except (InvalidSignature,ValueError,TypeError,KeyError) as exc:
        raise PermissionError("Invalid signature") from exc

def verify_chain(records,keys,request,telemetry,payload,model):
    if set(keys)!=set(DOMAINS) or len(set(keys.values()))!=3 or set(records)!=set(DOMAINS):
        raise PermissionError("Three independent public keys required")
    now=int(time.time())
    expected=(telemetry,payload,request)
    previous=None
    for domain,data in zip(DOMAINS,expected):
        body=verify(records[domain],keys[domain],domain)
        if body.get("sha256")!=hashlib.sha256(data).hexdigest() or body.get("model")!=model or body.get("parent")!=previous:
            raise PermissionError("Authorization binding mismatch")
        if type(body.get("issued")) is not int or type(body.get("expires")) is not int or not body["issued"]<=now<body["expires"] or body["expires"]-body["issued"]>3600:
            raise PermissionError("Authorization expired")
        previous=hashlib.sha256(canonical(records[domain])).hexdigest()
    return True
