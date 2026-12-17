"""Local evidence only; stream names do not establish Kubernetes identity."""
import re

PATTERNS={"timeout":r"\b(?:timeout|timed out)\b","connection_refused":r"\bconnection refused\b","oom":r"\b(?:oomkilled|out of memory)\b","error":r"\berror\b"}

def findings(logs):
    result=[]
    if not isinstance(logs,dict): return result
    for stream,raw in logs.items():
        entries=raw if isinstance(raw,list) else [raw]
        counts={k:0 for k in PATTERNS}
        evidence={k:[] for k in PATTERNS}
        for i,entry in enumerate(entries):
            if not isinstance(entry,str): continue
            for j,line in enumerate(entry.splitlines(),1):
                for category,pattern in PATTERNS.items():
                    if re.search(pattern,line,re.I):
                        counts[category]+=1
                        if len(evidence[category])<3:
                            evidence[category].append({"file":"logs.json","stream":stream,"entry":i,"line":j})
        if any(counts.values()):
            result.append({"stream":stream,"counts":counts,"evidence":evidence})
    return sorted(result,key=lambda r:-sum(r["counts"].values()))
