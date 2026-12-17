"""Review structured model output without treating prose as verified."""
from claim_extractor import extract
from report import evaluate

def review(case, report, aliases):
    if not isinstance(report,dict) or not isinstance(report.get("claims"),list) or len(report["claims"])>100:
        raise ValueError("Invalid report envelope")
    results=[]
    for i,row in enumerate(report["claims"]):
        try:
            if not isinstance(row,dict): raise ValueError("Invalid row")
            claim=extract({"claims":[row]},aliases)[0]
        except (ValueError,TypeError,KeyError):
            results.append({"index":i,"claim":None,"result":{"verdict":"INVALID_CLAIM","evidence":[]}})
            continue
        result=evaluate(case,[claim])[0]
        results.append({"index":i,**result})
    narrative=report.get("summary")
    unchecked=bool(narrative) or bool(set(report)-{"claims","summary"})
    valid=sum(r["result"]["verdict"]!="INVALID_CLAIM" for r in results)
    return {"results":results,"submitted_claims":len(results),"valid_structured_claims":valid,
            "structured_validation_fraction":valid/len(results) if results else None,
            "narrative_status":"UNCHECKED" if unchecked else "ABSENT",
            "semantic_claim_coverage":None,"report_verified":False}
