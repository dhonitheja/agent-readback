"""Offline gateway foundation. No network or model calls.
Only fixed vocabulary and bounded numeric observations leave raw telemetry.
Entity names are replaced by local aliases. Review exact projected bytes.
"""
import hashlib
import json
from pathlib import Path
from kubectl_parser import parse
from sandbox import check

ENUMS={
 "phase":{"Pending","Running","Succeeded","Failed","Unknown"},
 "display_status":{"Running","Pending","Completed","Error","CrashLoopBackOff","ImagePullBackOff","ErrImagePull","ContainerCreating","OOMKilled","Terminating","Unknown"},
 "waiting_reason":{"CrashLoopBackOff","ImagePullBackOff","ErrImagePull","ContainerCreating","PodInitializing","CreateContainerConfigError"},
 "last_termination_reason":{"OOMKilled","Error","Completed"},
 "container_ready":{"True","False"},
}
NUMERIC={"restart_count","pod_restart_count"}

def project_with_mapping(document):
    aliases={}
    rows=[]
    for o in parse(document):
        v=o.value
        if o.predicate in NUMERIC:
            if type(v) is not int or not 0<=v<=1000000: continue
        elif o.predicate in ENUMS:
            if type(v) is not str or v not in ENUMS[o.predicate]: continue
        else: continue
        key=(o.namespace,o.name,o.container)
        if key not in aliases: aliases[key]="entity_"+str(len(aliases)+1)
        row={"entity":aliases[key],"predicate":o.predicate,"value":v}
        if row not in rows: rows.append(row)
    return {"schema":"restricted-observations-v1","observations":rows}, {alias:key for key,alias in aliases.items()}

def project(document):
    return project_with_mapping(document)[0]

def payload(case):
    case=Path(case)
    check(case)
    doc=json.loads((case/"k8s_states.json").read_text(encoding="utf-8"))
    if not isinstance(doc,dict): raise ValueError("Unsupported capture")
    return json.dumps(project(doc),sort_keys=True,separators=(",",":")).encode("utf-8")

def approved_payload(case,audit,record,*,manifest=None,integrity_key=None,approval_key=None,model=None):
    """Host-only signed authorization; legacy records always fail closed."""
    if any(v is None for v in (manifest,integrity_key,approval_key,model)):
        raise PermissionError("Signed host authorization required")
    from signed_authorization import verified_payload
    try:
        approval=json.loads(Path(record).read_text(encoding="utf-8"))
        attestation=json.loads(Path(manifest).read_text(encoding="utf-8"))
        return verified_payload(case,audit,attestation,approval,integrity_key,approval_key,model)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        raise PermissionError("Invalid host authorization") from exc
