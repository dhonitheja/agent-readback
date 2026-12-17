"""Development-only diverse candidate authoring; never an independent oracle."""
import argparse
import hashlib
import json
import random
from pathlib import Path
from dataclasses import asdict
from claims import Claim
from benchmark_candidates import candidates
from benchmark_annotation import write
from benchmark_runner import manifest
from freeze_development import verify
from secure_gateway import project_with_mapping
from yaml_parser import parse_yaml_captures

def diversify(incident, document):
    projection,mapping=project_with_mapping(document)
    base=candidates(incident,projection,mapping,30)
    claims=[Claim(**r["claim"]) for r in base]
    out=list(claims)
    for c in claims[::6]:
        d=asdict(c)
        for change in (
            {"namespace":"readback-missing-namespace"},
            {"name":"readback-missing-pod"},
            {"container":"readback-missing-container"},
            {"time_scope":"before_capture"},
            {"uid":"readback-unconfirmed-uid"},
            {"predicate":"root_cause","expected":"network failure"},
        ):
            out.append(Claim(**(d|change)))
    captures=list(parse_yaml_captures(document))
    resources=[x["resource"] for x in captures]
    for kind,predicate in (("Service","selects_pod"),("Deployment","owns_pod")):
        count=0
        for r in resources:
            if r.get("kind")!=kind: continue
            m=r.get("metadata",{})
            ns,name=m.get("namespace"),m.get("name")
            if not ns or not name: continue
            pods=sorted({x["metadata"]["name"] for x in resources if x.get("kind")=="Pod" and x.get("metadata",{}).get("namespace")==ns and x["metadata"].get("name")})
            for pod in pods[:2]+["readback-missing-pod"]:
                out.append(Claim(ns,kind,name,predicate,pod))
            count+=1
            if count>=3: break
    unique={json.dumps(asdict(c),sort_keys=True):c for c in out}
    ordered=list(unique.values())
    random.Random(42+int(incident[-1])).shuffle(ordered)
    return [{"incident":incident,"claim_id":f"v2-{i:03d}","claim":asdict(c)} for i,c in enumerate(ordered[:100],1)]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parent/"data"
    freeze=root/"vault"/"development-freeze.json"
    verify(root,freeze)
    ids=sorted(json.loads(freeze.read_bytes())["cases"])
    if len(ids)!=3: raise PermissionError("Expected three development cases")
    rows=[]
    for i,key in enumerate(ids,1):
        doc=json.loads((root/"sandbox"/key/"k8s_states.json").read_bytes())
        rows.extend(diversify(f"dev{i}",doc))
    verify(root,freeze)
    if not rows: raise ValueError("No candidates")
    write(a.output,rows)
    print("Candidates:",len(rows))
    print("SHA256:",hashlib.sha256(a.output.read_bytes()).hexdigest())
    print("No oracle labels generated. Full-verifier candidates; restricted judge is not an equal-evidence comparator for all claims.")
if __name__=="__main__": main()
