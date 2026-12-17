"""Host-side development rehearsal only. Never calls a provider."""
import hashlib
import json
from pathlib import Path
from approval_gate import fingerprint
from audit_dispositions import validate_resolutions,scan_canaries
from secure_gateway import project_with_mapping
from public_authorization import canonical
from provider_gateway_v2 import build_request,rehearse
from anchored_ledger import AnchoredLedger
from sandbox import check
from report import evaluate
from claims import Claim

def prepare(case,audit,finding_ids,resolutions):
    case,audit=Path(case),Path(audit)
    check(case)
    before=fingerprint(case,audit)
    rows=json.loads(audit.read_text(encoding="utf-8")).get(case.name)
    if not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows):
        raise PermissionError("Missing or malformed case audit")
    actual_ids={hashlib.sha256(canonical(row)).hexdigest() for row in rows}
    if set(finding_ids)!=actual_ids:
        raise PermissionError("Audit finding mismatch")
    validate_resolutions(actual_ids,resolutions)
    document=json.loads((case/"k8s_states.json").read_text(encoding="utf-8"))
    projected,mapping=project_with_mapping(document)
    data=canonical(projected)
    request=build_request(data,"mock-v2",512)
    canaries={v for parts in mapping.values() for v in parts if isinstance(v,str) and v.strip()}
    logs=json.loads((case/"logs.json").read_text(encoding="utf-8"))
    if isinstance(logs,dict): canaries.update(k for k in logs if isinstance(k,str) and k.strip())
    scan_canaries(request,canaries)
    if fingerprint(case,audit)!=before: raise PermissionError("Capture changed during preparation")
    attestation=canonical({"fingerprint":before,"resolutions":resolutions,"finding_ids":sorted(actual_ids)})
    return attestation,data,request,mapping

def run(case,audit,finding_ids,resolutions,records,keys,ledger):
    if not isinstance(ledger,AnchoredLedger) or ledger.anchor is None: raise PermissionError("Authenticated host ledger required")
    attestation,data,request,mapping=prepare(case,audit,finding_ids,resolutions)
    receipt=rehearse(data=data,telemetry_attestation=attestation,records=records,keys=keys,ledger=ledger)
    request_id=receipt["request_id"]
    # No external transport exists: zero actual spend is known in this rehearsal.
    ledger.settle(request_id,0)
    claims=[]
    for row in json.loads(data)["observations"][:10]:
        namespace,name,container=mapping[row["entity"]]
        claims.append(Claim(namespace=namespace,kind="Pod",name=name,container=container,predicate=row["predicate"],expected=row["value"]))
    results=evaluate(case,claims)
    return {"mode":"offline_generated_controls","external_calls":0,"request_sha256":hashlib.sha256(request).hexdigest(),"receipt":receipt,"results":results,"independent_accuracy":None}
