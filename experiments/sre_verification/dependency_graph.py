"""Local capture topology; structural relationships never imply runtime traffic."""
import json
from collections import defaultdict
from telemetry import resources
from yaml_parser import parse_yaml_captures
from dependency_resolver import service_selects, controlled_by
from text_ownership import parse_owners
from sandbox import check

KINDS={"Pod","ReplicaSet","Deployment","Service"}
def build(document):
    nodes={}
    captures=defaultdict(list)
    edges=[]
    def node(key):
        if key not in nodes:
            nodes[key]={"id":"resource_"+str(len(nodes)+1),"namespace":key[0],"kind":key[1],"name":key[2]}
        return nodes[key]["id"]
    def add(obj,evidence):
        m=obj.get("metadata",{})
        key=(m.get("namespace"),obj.get("kind"),m.get("name"))
        if key[1] not in KINDS or not all(isinstance(x,str) and x for x in key): return
        node(key)
        captures[key].append((obj,evidence))
    for r in resources(document):
        add(r.obj,{"file":"k8s_states.json","pointer":r.pointer})
    for r in parse_yaml_captures(document):
        add(r["resource"],{"file":"k8s_states.json","command":r["command"],"item":r["item"]})
    def edge(a,b,kind,strength,evidence):
        edges.append({"from":node(a),"to":node(b),"type":kind,"strength":strength,"evidence":evidence})
    # Conflicting or incomplete duplicate captures abstain.
    for a,aa in captures.items():
        for b,bb in captures.items():
            if a[0]!=b[0]: continue
            if (a[1],b[1])==("Service","Pod"):
                fn=service_selects; kind="selects"; strength="label_selector"
            elif (a[1],b[1]) in {("Pod","ReplicaSet"),("ReplicaSet","Deployment")}:
                fn=controlled_by; kind="controlled_by"; strength="uid_backed"
            else: continue
            if all(fn(x,y) is True for x,_ in aa for y,_ in bb):
                edge(a,b,kind,strength,[e for _,e in aa+bb])
    conflicts=0
    for a,rows in parse_owners(document).items():
        targets={(k,n) for k,n,_ in rows}
        if len(targets)!=1:
            conflicts+=1; continue
        k,n=next(iter(targets)); b=(a[0],k,n)
        if (a[1],k) not in {("Pod","ReplicaSet"),("ReplicaSet","Deployment")}: continue
        if a in captures: continue  # Do not override structured evidence.
        edge(a,b,"controlled_by","name_backed",[e for _,_,e in rows])
    return {"nodes":list(nodes.values()),"edges":edges,"ownership_conflicts":conflicts,
            "runtime_dependencies":[],"temporal_correlation":"not_established",
            "root_cause":"not_established","scope":"Captured structural relationships only; no runtime call graph or confirmed blast radius."}

def correlate(graph,findings):
    # Stream names alone are not Kubernetes resource identities.
    groups=defaultdict(list)
    for f in findings:
        refs=f.get("evidence",[])
        streams={e.get("stream") for e in refs if e.get("file")=="logs.json" and isinstance(e.get("stream"),str)}
        if len(streams)==1:
            groups[next(iter(streams))].append(f["observation"]["id"])
    return {"stream_groups":[{"stream":s,"signal_ids":ids,"resource_binding":"not_established"} for s,ids in sorted(groups.items())],
            "confirmed_affected_resources":[],"potential_blast_radius":"not_established",
            "temporal_correlation":"not_established","root_cause":"not_established"}

def inspect(case,findings):
    check(case)
    graph=build(json.loads((case/"k8s_states.json").read_text(encoding="utf-8")))
    return {"graph":graph,"correlation":correlate(graph,findings)}
