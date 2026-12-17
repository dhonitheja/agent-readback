"""Candidate authoring aid; generated claims are not independent ground truth."""
import argparse
import hashlib
import json
from pathlib import Path
from freeze_development import verify
from secure_gateway import project_with_mapping,ENUMS,NUMERIC
from benchmark_annotation import write

def candidates(incident,projection,mapping,limit=30):
    rows=[]; seen=set()
    for obs in projection["observations"]:
        namespace,name,container=mapping[obs["entity"]]
        predicate=obs["predicate"]; value=obs["value"]
        alternate=(value+1 if value<1000000 else value-1) if predicate in NUMERIC else next(v for v in sorted(ENUMS[predicate]) if v!=value)
        for expected in (value,alternate):
            claim={"namespace":namespace,"kind":"Pod","name":name,"container":container,"predicate":predicate,"expected":expected}
            key=json.dumps(claim,sort_keys=True)
            if key in seen: continue
            seen.add(key)
            rows.append({"incident":incident,"claim_id":f"c{len(rows)+1:03d}","claim":claim})
            if len(rows)>=limit: return rows
    return rows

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
        rows.extend(candidates(f"dev{i}",*project_with_mapping(doc)))
    verify(root,freeze)
    if not rows: raise ValueError("No supported candidates")
    write(a.output,rows)
    print("Candidate count:",len(rows))
    print("SHA256:",hashlib.sha256(a.output.read_bytes()).hexdigest())
    print("Private authoring aid only: review, diversify and independently annotate before scoring.")
if __name__=="__main__": main()
