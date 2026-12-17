"""Interactive host-only mock authorization. No live provider or automatic audit approval."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from public_authorization import DOMAINS,canonical
from host_signer import generate,issue
from offline_workflow import prepare,run
from anchored_ledger import AnchoredLedger
from freeze_development import verify

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["init","review","run"])
    p.add_argument("--case",type=int,choices=[1,2,3],default=1)
    p.add_argument("--resolutions",type=Path)
    p.add_argument("--output",type=Path)
    p.add_argument("--host",type=Path,required=True)
    a=p.parse_args()
    root=Path("data").resolve()
    host=a.host.resolve()
    if host==root or root in host.parents: raise PermissionError("Host keys must be outside data")
    if a.action=="init":
        host.mkdir(mode=0o700)
        generate(host/"keys")
        key=os.urandom(32)
        with (host/"ledger.key").open("xb") as f: f.write(key)
        AnchoredLedger.initialize(host/"ledger.db",key,host/"checkpoint")
        return
    verify(root,root/"vault"/"development-freeze.json")
    rows=json.loads((root/"vault"/"pilot_manifest.json").read_text())["cases"]
    dev=[r for r in rows if r["split"]=="development"]
    case=root/"sandbox"/dev[a.case-1]["opaque_id"]
    audit=root/"vault"/"audit_findings.json"
    findings=json.loads(audit.read_text())[case.name]
    ids={hashlib.sha256(canonical(row)).hexdigest():row for row in findings}
    if a.action=="review":
        print(json.dumps(ids,indent=2))
        return
    if not a.resolutions or not a.output: p.error("run requires resolutions and output")
    if not sys.stdin.isatty(): raise PermissionError("Interactive approval required")
    resolutions=json.loads(a.resolutions.read_text())
    att,data,request,_=prepare(case,audit,set(ids),resolutions)
    print(request.decode())
    print("Request SHA256:",hashlib.sha256(request).hexdigest())
    if input("Authorize offline rehearsal? Type APPROVE: ")!="APPROVE": raise PermissionError("Denied")
    records,keys={},{}
    parent=None
    for domain,value in zip(DOMAINS,(att,data,request)):
        key=Ed25519PrivateKey.from_private_bytes((host/"keys"/(domain+".key")).read_bytes())
        keys[domain]=(host/"keys"/(domain+".pub")).read_bytes()
        records[domain]=issue(key,domain,value,"mock-v2",parent)
        parent=hashlib.sha256(canonical(records[domain])).hexdigest()
    ledger=AnchoredLedger(host/"ledger.db",(host/"ledger.key").read_bytes(),host/"checkpoint")
    result=run(case,audit,set(ids),resolutions,records,keys,ledger)
    verify(root,root/"vault"/"development-freeze.json")
    with a.output.open("x",encoding="utf-8") as f: json.dump(result,f,indent=2,default=lambda x:x.value)
    print("Offline rehearsal complete; no external calls")

if __name__=="__main__": main()
