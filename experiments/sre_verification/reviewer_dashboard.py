"""Local desktop reviewer UI; never runs predictions or sends telemetry."""
import argparse
import json
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText
from pathlib import Path
from benchmark_annotation import load_claims, validate, write
from benchmark_score import LABELS, ABSTAIN
from freeze_development import verify

def review_excerpts(doc,c):
    """Show narrow source excerpts, never inferred verdicts or environment values."""
    import re
    if c["kind"]!="Pod": return []
    ns=re.escape(c["namespace"]);name=re.escape(c["name"])
    excerpts=[]
    for command,value in doc.items():
        if not isinstance(value,str) or not isinstance(command,str): continue
        if re.fullmatch(r"kubectl get pods(?: [a-z0-9.-]+)? -n "+ns+r"(?: -o wide| --show-labels)?",command):
            for line in value.splitlines():
                fields=line.split()
                if len(fields)>=5 and fields[0]==c["name"]:
                    excerpts.append(command+"\\nNAME READY STATUS RESTARTS AGE (first five fields)\\n"+" ".join(fields[:5]))
        elif re.fullmatch(r"kubectl describe pods? "+name+r" -n "+ns,command):
            section=None;container=None;lines=[]
            for line in value.splitlines():
                if line and not line[0].isspace():
                    section=line.strip() if line.strip() in ("Containers:","Init Containers:") else None
                    container=None
                elif section and re.fullmatch(r"  [a-z0-9.-]+:",line):
                    container=line.strip()[:-1]
                elif section and container==c.get("container") and container is not None:
                    if re.fullmatch(r"    (?:State|Last State|Ready|Restart Count):\\s+[A-Za-z0-9]+",line) or re.fullmatch(r"      Reason:\\s+[A-Za-z0-9]+",line):
                        lines.append(line)
            if lines: excerpts.append(command+"\\nContainer: "+c["container"]+"\\n"+"\\n".join(lines))
    return excerpts

def export_rows(claims,saved,output):
    rows=validate(claims,list(saved.values()))
    write(output,[rows[k] for k in sorted(rows)])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--claims",type=Path,required=True)
    p.add_argument("--claims-sha256",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    claims,sha=load_claims(a.claims)
    if sha!=a.claims_sha256: raise PermissionError("Claim hash mismatch")
    root=Path(__file__).resolve().parent/"data"
    freeze=root/"vault"/"development-freeze.json"
    verify(root,freeze)
    ids=sorted(json.loads(freeze.read_bytes())["cases"])
    keys=sorted(claims)
    if len(ids)!=3 or any(k[0] not in ("dev1","dev2","dev3") for k in keys):
        raise PermissionError("Development only")
    if a.output.exists(): raise FileExistsError(a.output)
    if Path(__file__).resolve().parents[2] in a.output.resolve().parents:
        raise PermissionError("Keep annotations outside repository")
    draft=a.output.with_suffix(".draft.json")
    saved={}
    if draft.exists():
        d=json.loads(draft.read_bytes())
        if d["sha"]!=sha: raise PermissionError("Draft hash mismatch")
        saved={(r["incident"],r["claim_id"]):r for r in d["rows"]}
        if not set(saved)<=set(keys): raise ValueError("Unexpected draft keys")
    win=tk.Tk()
    win.title("Readback SRE | Blind local reviewer")
    win.geometry("1150x780")
    win.minsize(800,600)
    style=ttk.Style(win)
    style.configure("TButton",padding=6)
    ttk.Label(win,text="READBACK SRE  /  Evidence review",font=("Segoe UI",18,"bold")).pack(pady=8)
    pos=next((i for i,k in enumerate(keys) if k not in saved),0)
    progress=ttk.Label(win);progress.pack(pady=8)
    meter=ttk.Progressbar(win,maximum=len(keys));meter.pack(fill="x",padx=12)
    ttk.Label(win,text="Claim to assess").pack(anchor="w",padx=12)
    claimbox=ScrolledText(win,height=10,wrap="word");claimbox.pack(fill="x",padx=12)
    ttk.Label(win,text="Captured evidence (not a predicted verdict)").pack(anchor="w",padx=12)
    evidence=ScrolledText(win,wrap="word");evidence.pack(fill="both",expand=True,padx=12,pady=8)
    ttk.Label(win,text="Select verdict").pack(anchor="w",padx=12)
    verdict=tk.StringVar()
    ttk.Combobox(win,textvariable=verdict,values=[v for v in LABELS+ABSTAIN if v!="INVALID_CLAIM"],state="readonly").pack(fill="x",padx=12)
    ttk.Label(win,text="Evidence note (command and observed value; minimum 15 characters)").pack()
    note=ScrolledText(win,height=3,wrap="word");note.pack(fill="x",padx=12)
    def show():
        meter["value"]=len(saved)
        k=keys[pos];c=json.loads(claims[k]["claim_text"])
        progress.config(text=f"Claim {pos+1}/{len(keys)} | Saved {len(saved)} | {k[0]} {k[1]}")
        claimbox.config(state="normal");claimbox.delete("1.0","end");claimbox.insert("1.0",json.dumps(c,indent=2));claimbox.config(state="disabled")
        doc=json.loads((root/"sandbox"/ids[int(k[0][-1])-1]/"k8s_states.json").read_bytes())
        excerpts=review_excerpts(doc,c)
        evidence.config(state="normal");evidence.delete("1.0","end")
        evidence.insert("1.0","\n\n".join(excerpts) or "No matching table excerpt. Inspect permitted local capture separately. Absence here is not proof.")
        evidence.config(state="disabled")
        r=saved.get(k,{})
        verdict.set(r.get("verdict",""));note.delete("1.0","end");note.insert("1.0",r.get("evidence_note",""))
    def save():
        v=verdict.get();n=note.get("1.0","end").strip()
        if v not in LABELS+ABSTAIN or v=="INVALID_CLAIM" or len(n)<15:
            messagebox.showerror("Review","Select a verdict and enter an evidence note.");return False
        k=keys[pos];saved[k]={"incident":k[0],"claim_id":k[1],"verdict":v,"evidence_note":n}
        tmp=draft.with_suffix(".tmp")
        tmp.write_text(json.dumps({"sha":sha,"rows":list(saved.values())},indent=2),encoding="utf-8")
        tmp.replace(draft)
        meter["value"]=len(saved)
        progress.config(text=f"Claim {pos+1}/{len(keys)} | Saved {len(saved)}")
        return True
    def move(delta):
        nonlocal pos
        if save():
            pos=max(0,min(len(keys)-1,pos+delta));show()
    def skip(delta):
        nonlocal pos
        if messagebox.askyesno("Navigate","Navigate without saving current edits?"):
            pos=max(0,min(len(keys)-1,pos+delta));show()
    def export():
        try:
            if not save(): return
            verify(root,freeze)
            export_rows(claims,saved,a.output)
            messagebox.showinfo("Export","Completed annotation exported.")
            win.destroy()
        except Exception as exc: messagebox.showerror("Export",str(exc))
    bar=ttk.Frame(win);bar.pack(pady=8)
    for label,fn in [("Save & previous",lambda:move(-1)),("Save",save),("Skip",lambda:skip(1)),("Back without save",lambda:skip(-1)),("Save & next",lambda:move(1)),("Export complete review",export)]:
        ttk.Button(bar,text=label,command=fn).pack(side="left",padx=5)
    win.protocol("WM_DELETE_WINDOW",lambda: win.destroy() if messagebox.askyesno("Close","Close? Unsaved edits to this claim will be lost.") else None)
    show();win.mainloop()

if __name__=="__main__": main()
