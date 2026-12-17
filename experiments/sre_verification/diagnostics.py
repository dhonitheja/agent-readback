"""Local-only diagnostic summary. Not an approved external model payload."""
import json
import re
import csv
from collections import Counter, defaultdict
from pathlib import Path
from sandbox import check
from secure_gateway import project
from entity_mapping import mapping
from text_ownership import parse_owners

def summarize(document, logs, alerts, metrics=None):
    projection=project(document)
    identities=mapping(document)
    aliases={key:alias for alias,key in identities.items()}
    nodes=[{"id":alias,"kind":"Container" if key[2] is not None else "Pod"} for alias,key in identities.items()]
    links=[]
    for alias,(ns,name,container) in identities.items():
        if container is not None and (ns,name,None) in aliases:
            links.append({"from":alias,"to":aliases[(ns,name,None)],"type":"container_of"})
    owners=parse_owners(document)
    owner_ids={}
    def owner_id(ns,kind,name):
        key=(ns,kind,name)
        if key not in owner_ids:
            owner_ids[key]="owner_"+str(len(owner_ids)+1)
            nodes.append({"id":owner_ids[key],"kind":kind})
        return owner_ids[key]
    conflicts=0
    for (ns,kind,name),rows in owners.items():
        targets={(r[0],r[1]) for r in rows}
        if len(targets)!=1:
            conflicts+=1
            continue
        target_kind,target_name=next(iter(targets))
        if (kind,target_kind) not in {("Pod","ReplicaSet"),("ReplicaSet","Deployment")}:
            continue
        source=aliases.get((ns,name,None)) if kind=="Pod" else owner_id(ns,kind,name)
        if source:
            links.append({"from":source,"to":owner_id(ns,target_kind,target_name),"type":"controlled_by","strength":"name_backed"})
    categories=Counter()
    patterns={"timeout":r"\b(?:timeout|timed out)\b","connection_refused":r"\bconnection refused\b","oom":r"\b(?:oomkilled|out of memory)\b","error":r"\berror\b"}
    streams=logs if isinstance(logs,dict) else {}
    for stream in streams.values():
        entries=stream if isinstance(stream,list) else [stream]
        for entry in entries:
            if isinstance(entry,str):
                for category,pattern in patterns.items():
                    categories[category]+=sum(bool(re.search(pattern,line,re.I)) for line in entry.splitlines())
    signals=Counter()
    for row in projection["observations"]:
        if row["predicate"] in {"restart_count","pod_restart_count"} and row["value"]>0:
            signals["nonzero_restart_observations"]+=1
        if row["predicate"]=="container_ready" and row["value"]=="False":
            signals["not_ready_observations"]+=1
    return {"schema":"local-diagnostics-v1","external_model_approved":False,
            "nodes":nodes,"links":links,"ownership_conflicts":conflicts,
            "observations":projection["observations"],"signals":dict(signals),
            "log_keyword_line_counts":dict(categories),
            "coverage":{"state_observations":len(projection["observations"]),"log_streams":len(streams),
                        "alert_capture_nonempty":bool(alerts),"metrics_file_present":bool(metrics and metrics.is_file())},
            "limitations":["Keyword matches are not root causes","Ownership is name-backed, not UID-backed","Missing or empty captures do not prove absence of faults","Metric anomaly detection requires validated units and baseline"]}

def inspect_case(case):
    case=Path(case)
    check(case)
    def read(name):
        return json.loads((case/name).read_text(encoding="utf-8"))
    return summarize(read("k8s_states.json"),read("logs.json"),read("alert.json"),case/"metrics.csv")
