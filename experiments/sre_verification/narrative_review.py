"""Recognize a small explicit grammar; never certify arbitrary prose."""
import re
from collections import Counter
from reliable_review import review

RULES=[
 (r"all (?:pods|entities) (?:are|were) (?:in a )?running(?: phase)?", "phase","Running"),
 (r"(?:with )?no pod restarts", "pod_restart_count",0),
 (r"all containers (?:are|were) ready", "container_ready","True"),
 (r"(?:with )?no (?:container )?restarts", "restart_count",0),
]

def inspect_narrative(case,report,aliases,observations):
    summary=report.get("summary","")
    if not isinstance(summary,str) or len(summary)>4000: raise ValueError("Invalid summary")
    clauses=re.split(r"\s+and\s+|\s+(?=with no)|[.;]",summary.strip().lower())
    clauses=[c.strip() for c in clauses if c.strip()]
    assertions=[]
    for clause in clauses:
        match=next(((p,v) for pattern,p,v in RULES if re.fullmatch(pattern,clause)),None)
        if match is None:
            assertions.append({"text":clause,"status":"UNPARSED","results":[]})
            continue
        p,v=match
        container=p in {"container_ready","restart_count"}
        targets=[e for e,parts in aliases.items() if (parts[2] is not None)==container]
        # Only quantify over known aliases, not the entire cluster.
        rows=[{"entity":e,"predicate":p,"value":v} for e in targets]
        results=[]
        for start in range(0,len(rows),100):
            results.extend(review(case,{"claims":rows[start:start+100]},aliases)["results"])
        counts=Counter(str(getattr(r["result"]["verdict"],"value",r["result"]["verdict"])) for r in results)
        status="CONTRADICTED_IN_CAPTURE" if counts["CONTRADICTED"] else "SUPPORTED_FOR_KNOWN_ALIASES" if results and counts["VERIFIED"]==len(results) else "INSUFFICIENT"
        assertions.append({"text":clause,"status":status,"results":results,"scope":"known aliases only"})
    recognized=sum(a["status"]!="UNPARSED" for a in assertions)
    return {"assertions":assertions,"recognized_clauses":recognized,"total_clauses":len(assertions),
        "grammar_coverage":recognized/len(assertions) if assertions else None,
        "semantic_claim_coverage":None,"report_verified":False,
        "limitation":"Limited grammar; unknown clauses and universal cluster scope are not certified."}
