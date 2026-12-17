"""Conservative count grammar; never certify the full narrative."""
import re
from collections import defaultdict
PATTERN=re.compile(r"['\"]?(connection_refused|timeout|error|oom)['\"]?\s+category(?:\s+signals)?\s+(?:has|have|having)\s+(?:a total of\s+|only\s+)?(\d+)\s+(?:occurrences|matches)",re.I)
def inspect(summary,projection,evidence):
    totals=defaultdict(int)
    refs=defaultdict(list)
    for row in projection["signals"]:
        if row["kind"]=="log_keyword_count":
            totals[row["category"]]+=row["value"]
            refs[row["category"]].extend(evidence[row["id"]])
    results=[]
    for m in PATTERN.finditer(summary):
        category=m.group(1).lower()
        stated=int(m.group(2))
        observed=totals.get(category)
        # Projection can omit streams; a smaller asserted total is contradicted,
        # but equality is only consistency with selected signals.
        verdict="INSUFFICIENT_TELEMETRY" if observed is None or stated>observed else "CONTRADICTED" if stated<observed else "CONSISTENT_WITH_SELECTED_SIGNALS"
        results.append({"text":m.group(),"category":category,"stated":stated,"observed_selected":observed,"verdict":verdict,"evidence":refs[category]})
    return {"assertions":results,"contradictions":sum(r["verdict"]=="CONTRADICTED" for r in results),"summary_verified":False,"limitation":"Selected stream keyword counts only; unmatched prose and unique incident counts are not verified."}
