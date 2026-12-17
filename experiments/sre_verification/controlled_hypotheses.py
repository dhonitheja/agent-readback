"""Only predefined possible explanations; never certify causality."""
RULES={
 "SERVICE_CONNECTIVITY_ISSUE":("log_keyword_count","connection_refused","Possible service connectivity issue.","Inspect service endpoints and connectivity."),
 "TIMEOUT_ISSUE":("log_keyword_count","timeout","Possible request latency or timeout issue.","Inspect request timing and timeout configuration."),
 "ERROR_SOURCE":("log_keyword_count","error","Captured error matches warrant investigation.","Inspect the referenced log entries."),
 "METRIC_DEVIATION":("metric_outlier",None,"A metric deviation warrants investigation.","Inspect the metric series and its baseline."),
}
def evaluate(proposals,findings):
    registry={f["observation"]["id"]:f for f in findings}
    accepted=[]; rejected=[]
    if not isinstance(proposals,list) or len(proposals)>10: raise ValueError("Invalid hypotheses")
    for i,h in enumerate(proposals):
        if not isinstance(h,dict) or set(h)!={"type","evidence_ids"} or not isinstance(h["type"],str) or h["type"] not in RULES:
            rejected.append({"index":i,"reason":"invalid hypothesis type or fields"}); continue
        ids=h["evidence_ids"]
        if not isinstance(ids,list) or not 1<=len(ids)<=5 or any(type(x) is not str for x in ids) or len(set(ids))!=len(ids):
            rejected.append({"index":i,"reason":"invalid references"}); continue
        kind,category,wording,check=RULES[h["type"]]
        if any(x not in registry or registry[x]["observation"]["kind"]!=kind or (category is not None and registry[x]["observation"]["category"]!=category) or registry[x]["observation"]["value"]<=0 for x in ids):
            rejected.append({"index":i,"reason":"references do not support hypothesis type"}); continue
        accepted.append({"type":h["type"],"evidence_ids":ids,"text":wording,"recommended_check":check,"verdict":"UNVERIFIED_HYPOTHESIS"})
    return {"accepted":accepted,"rejected":rejected}
