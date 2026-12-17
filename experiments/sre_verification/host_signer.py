"""Host-only signer. Never mount private keys into a provider container."""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PrivateFormat,PublicFormat,NoEncryption
from public_authorization import DOMAINS,canonical,message

def generate(directory):
    directory=Path(directory)
    directory.mkdir(mode=0o700)
    for domain in DOMAINS:
        key=Ed25519PrivateKey.generate()
        fd=os.open(directory/(domain+".key"),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"wb") as f:
            f.write(key.private_bytes(Encoding.Raw,PrivateFormat.Raw,NoEncryption()))
        (directory/(domain+".pub")).write_bytes(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw))

def issue(key,domain,data,model,parent=None,ttl=900):
    if type(ttl) is not int or not 1<=ttl<=3600 or not model.strip(): raise ValueError("Invalid authorization")
    now=int(time.time())
    body={"sha256":hashlib.sha256(data).hexdigest(),"model":model,"parent":parent,"issued":now,"expires":now+ttl}
    return {"body":body,"signature":key.sign(message(domain,body)).hex()}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",choices=["generate","issue"])
    p.add_argument("directory",type=Path)
    p.add_argument("--domain",choices=DOMAINS)
    p.add_argument("--input",type=Path)
    p.add_argument("--model")
    p.add_argument("--parent",type=Path)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.command=="generate": generate(a.directory); return
    if not all((a.domain,a.input,a.model,a.output)): p.error("Missing issuance arguments")
    if (a.domain==DOMAINS[0]) != (a.parent is None): p.error("Parent required for downstream approval")
    if input("Authorize exact file bytes? Type APPROVE: ")!="APPROVE": raise PermissionError("Denied")
    parent=hashlib.sha256(canonical(json.loads(a.parent.read_text()))).hexdigest() if a.parent else None
    key=Ed25519PrivateKey.from_private_bytes((a.directory/(a.domain+".key")).read_bytes())
    with a.output.open("x",encoding="utf-8") as f: json.dump(issue(key,a.domain,a.input.read_bytes(),a.model,parent),f)
if __name__=="__main__": main()
