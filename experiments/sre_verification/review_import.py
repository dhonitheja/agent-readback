"""Review manually supplied reports without sending telemetry to any model."""
import argparse
import json
from pathlib import Path
from freeze_development import verify
from secure_gateway import project_with_mapping
from reliable_review import review

def review_bytes(root,index,raw):
    root=Path(root).resolve()
    verify(root,root/"vault"/"development-freeze.json")
    rows=json.loads((root/"vault"/"pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    dev=[r for r in rows if r["split"]=="development"]
    if type(index) is not int or index not in (1,2,3) or len(dev)!=3:
        raise PermissionError("Development case required")
    case=root/"sandbox"/dev[index-1]["opaque_id"]
    if len(raw)>262144: raise ValueError("Report too large")
    report=json.loads(raw)
    if not isinstance(report,dict): raise ValueError("Expected report object")
    doc=json.loads((case/"k8s_states.json").read_text(encoding="utf-8"))
    _,aliases=project_with_mapping(doc)
    result=review(case,report,aliases)
    verify(root,root/"vault"/"development-freeze.json")
    return {"mode":"imported_structured_report","external_calls":0,**result}

def review_file(root,index,source):
    with Path(source).open("rb") as f: raw=f.read(262145)
    return review_bytes(root,index,raw)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("case",type=int,choices=[1,2,3])
    p.add_argument("report",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    result=review_file("data",a.case,a.report)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,default=lambda x:x.value)
    print("Reviewed",result["submitted_claims"],"structured claims; narrative not certified")
