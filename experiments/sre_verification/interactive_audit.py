"""Host-only audit review; no automatic dispositions or external calls."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from public_authorization import canonical
from audit_dispositions import validate_resolutions
from freeze_development import verify
from approval_gate import fingerprint

def contexts(case,row):
    name=row.get("file")
    if name not in {"k8s_states.json","logs.json","alert.json","metrics.csv"}:
        raise ValueError("Unexpected audit source")
    term=row.get("term")
    if not isinstance(term,str) or not term.strip(): return []
    # Normalize punctuation as the overlap scanner does; display bounded local excerpts.
    norm=lambda s: re.sub(r"[^a-z0-9]+"," ",s.lower()).strip()
    needle=norm(term)
    raw=(case/name).read_text(encoding="utf-8")
    matches=[]
    if name.endswith(".json"):
        obj=json.loads(raw)
        if isinstance(obj,dict):
            for key,value in obj.items():
                if "secret" in str(key).lower(): continue
                lines=value.splitlines() if isinstance(value,str) else [str(v) for v in value] if isinstance(value,list) else []
                for line in lines:
                    if needle in norm(line):
                        matches.append((str(key)[:160],line[:240]))
                        if len(matches)>=3: return matches
    else:
        for line in raw.splitlines():
            if needle in norm(line): matches.append((name,line[:240]))
            if len(matches)>=3: break
    return matches

def collect(case,rows,ask=input,show=print):
    ids={hashlib.sha256(canonical(row)).hexdigest():row for row in rows}
    result={}
    for n,(key,row) in enumerate(ids.items(),1):
        show(f"Finding {n}/{len(ids)}: "+json.dumps(row))
        excerpts=contexts(case,row)
        for source,line in excerpts: show(json.dumps({"source":source,"excerpt":line}))
        if not excerpts: show("No matching excerpt found; investigate before deciding.")
        while True:
            choice=ask("1=false_positive, 2=accepted_risk, q=quit: ").strip()
            if choice=="q": raise PermissionError("Review cancelled")
            if choice in {"1","2"}: break
        while True:
            note=ask("Your justification (20-2000 characters): ").strip()
            if 20<=len(note)<=2000: break
        result[key]={"disposition":{"1":"false_positive","2":"accepted_risk"}[choice],"note":note}
    validate_resolutions(ids,result)
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--case",type=int,choices=[1,2,3],required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if not sys.stdin.isatty(): raise PermissionError("Interactive terminal required")
    root=Path("data").resolve()
    verify(root,root/"vault"/"development-freeze.json")
    rows=json.loads((root/"vault"/"pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    dev=[r for r in rows if r["split"]=="development"]
    case=root/"sandbox"/dev[a.case-1]["opaque_id"]
    audit=root/"vault"/"audit_findings.json"
    before=fingerprint(case,audit)
    findings=json.loads(audit.read_text(encoding="utf-8"))[case.name]
    print("Local excerpts may contain sensitive telemetry. Do not share terminal output.")
    result=collect(case,findings)
    if fingerprint(case,audit)!=before: raise PermissionError("Audit or capture changed")
    verify(root,root/"vault"/"development-freeze.json")
    with a.output.open("x",encoding="utf-8") as f: json.dump(result,f,indent=2)
    print("Saved",len(result),"human dispositions; no external calls")

if __name__=="__main__": main()
