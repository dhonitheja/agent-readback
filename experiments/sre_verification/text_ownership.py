"""Name-backed ownership evidence; never infer from resource names."""
import re
import shlex
from collections import defaultdict
from claims import Verdict

def parse_owners(document):
    edges=defaultdict(list)
    for command,output in document.items():
        if not isinstance(output,str): continue
        try: args=shlex.split(command)
        except ValueError: continue
        if len(args)<4 or args[:2]!=["kubectl","describe"]: continue
        kind={"pod":"Pod","pods":"Pod","rs":"ReplicaSet","replicaset":"ReplicaSet","replicasets":"ReplicaSet"}.get(args[2])
        if not kind or "-n" not in args: continue
        idx=args.index("-n")
        if idx+1>=len(args): continue
        ns=args[idx+1]
        fields=defaultdict(list)
        for i,line in enumerate(output.splitlines(),1):
            m=re.match(r"^(Name|Namespace|Controlled By):\s*(.*?)\s*$",line)
            if m: fields[m[1]].append((m[2],i))
        if any(len(fields[k])!=1 for k in ("Name","Namespace","Controlled By")): continue
        name=fields["Name"][0][0]
        if fields["Namespace"][0][0]!=ns or args[3]!=name: continue
        owner,line=fields["Controlled By"][0]
        m=re.fullmatch(r"(ReplicaSet|Deployment)/([^\s/]+)",owner)
        if not m: continue
        edges[(ns,kind,name)].append((m[1],m[2],{"file":"k8s_states.json","command":command,"line":line,"strength":"name_backed"}))
    return edges

def verify_name_ownership(claim,edges):
    def result(v,e=()):
        return {"verdict":v,"evidence":list(e),"strength":"name_backed"}
    if claim.kind!="Deployment" or claim.predicate!="owns_pod_by_name":
        return result(Verdict.NOT_VERIFIABLE)
    if claim.uid or claim.container or claim.time_scope!="snapshot" or not isinstance(claim.expected,str):
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    def unique(key,kind):
        rows=edges.get(key,[])
        targets={(r[0],r[1]) for r in rows}
        if len(targets)!=1: return None
        k,n=next(iter(targets))
        return (n,[r[2] for r in rows]) if k==kind else None
    first=unique((claim.namespace,"Pod",claim.expected),"ReplicaSet")
    if not first: return result(Verdict.INSUFFICIENT_TELEMETRY)
    second=unique((claim.namespace,"ReplicaSet",first[0]),"Deployment")
    if not second: return result(Verdict.INSUFFICIENT_TELEMETRY)
    return result(Verdict.VERIFIED if second[0]==claim.name else Verdict.CONTRADICTED,first[1]+second[1])
