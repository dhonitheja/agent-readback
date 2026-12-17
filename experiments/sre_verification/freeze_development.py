import hashlib
import json
import re
from pathlib import Path
from sandbox import check

def snapshot(root):
    root=Path(root).resolve()
    rows=json.loads((root/"vault"/"pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    ids=[r["opaque_id"] for r in rows if r["split"]=="development"]
    if len(rows)!=10 or len(ids)!=3 or len(set(ids))!=3:
        raise PermissionError("Unexpected split")
    base=root/"sandbox"
    if base.is_symlink() or {p.name for p in base.iterdir()}!=set(ids):
        raise PermissionError("Unexpected development directory")
    result={}
    for key in sorted(ids):
        case=base/key
        if not re.fullmatch("[0-9a-f]{64}",key) or case.is_symlink() or not case.is_dir():
            raise PermissionError("Invalid development case")
        check(case)
        files={}
        for f in sorted(case.iterdir()):
            if f.is_symlink() or not f.is_file():
                raise PermissionError("Unexpected capture entry")
            files[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
        result[key]=files
    return {"schema":"development-freeze-v1","cases":result}

def freeze(root,output):
    data=json.dumps(snapshot(root),sort_keys=True,separators=(",",":")).encode()
    with Path(output).open("xb") as f: f.write(data)
    return hashlib.sha256(data).hexdigest()

def verify(root,output):
    if json.loads(Path(output).read_bytes())!=snapshot(root):
        raise PermissionError("Development freeze mismatch")

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["freeze","verify"])
    p.add_argument("--output",default="data/vault/development-freeze.json")
    a=p.parse_args()
    if a.action=="freeze": print(freeze("data",a.output))
    else:
        verify("data",a.output)
        print("Development freeze verified")
