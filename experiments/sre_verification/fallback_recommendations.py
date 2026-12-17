"""Read-only investigation recommendations independent of model proposals."""
from controlled_hypotheses import RULES

def recommend(grounded):
    checks=[]
    for code,(kind,category,_,check) in RULES.items():
        ids=[f["observation"]["id"] for f in grounded["findings"]
             if f.get("evidence") and f["observation"]["kind"]==kind
             and (category is None or f["observation"]["category"]==category)
             and f["observation"]["value"]>0]
        if ids:
            checks.append({"type":code,"evidence_ids":ids,"recommended_check":check,
                           "source":"deterministic_verified_findings","status":"SUGGESTED_CHECK"})
    if grounded["metric_status"]!="screened":
        checks.append({"type":"METRIC_COVERAGE","evidence_ids":[],
                       "recommended_check":"Obtain usable metric telemetry before drawing performance conclusions.",
                       "source":"telemetry_coverage","status":"SUGGESTED_CHECK"})
    if not grounded["coverage_complete"]:
        checks.append({"type":"INCOMPLETE_VERIFICATION","evidence_ids":[],
                       "recommended_check":"Review rejected or unverified signals before drawing conclusions.",
                       "source":"verification_coverage","status":"SUGGESTED_CHECK"})
    return checks
