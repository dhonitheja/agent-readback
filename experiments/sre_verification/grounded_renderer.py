"""Model selects evidence; only captured observations supply factual values."""
def render(selection, projection, evidence, verify):
    registry={r["id"]:r for r in projection["signals"]}
    if len(registry)!=len(projection["signals"]): raise ValueError("Duplicate registry IDs")
    if not isinstance(selection,list) or not 0<=len(selection)<=5:
        raise ValueError("Expected zero to five evidence IDs")
    if any(type(x) is not str for x in selection): raise ValueError("Invalid evidence ID type")
    if len(set(selection))!=len(selection): raise ValueError("Duplicate selection")
    findings=[]; rejected=[]
    for ref in selection:
        if ref not in registry: rejected.append({"id":ref,"reason":"unknown evidence ID"})
    for ref in registry:
        if ref not in registry:
            rejected.append({"id":ref,"reason":"unknown evidence ID"}); continue
        row=registry[ref]
        result=verify(row)
        if result.get("verdict")!="VERIFIED" or not result.get("evidence"):
            rejected.append({"id":ref,"reason":"not verified"}); continue
        if row["kind"]=="log_keyword_count":
            sentence=f"{ref}: {row['value']} captured {row['category']} keyword matches in one log stream."
        elif row["kind"]=="metric_outlier":
            sentence=f"{ref}: one selected metric sample flagged {row['category']} its screening baseline."
        else:
            rejected.append({"id":ref,"reason":"unknown signal kind"}); continue
        findings.append({"observation":row,"text":sentence,"evidence":result["evidence"]})
    return {"findings":findings,"rejected":rejected,
            "summary":" ".join(x["text"] for x in findings) or "No selected findings verified.",
            "model_selected_ids":selection,"available_count":len(registry),"verified_count":len(findings),"coverage_complete":len(findings)==len(registry),"metric_status":projection["metric_status"],"root_cause":"not_established",
            "scope":"Selected captured signals only; keyword matches may overlap; not a complete incident diagnosis.",
            "report_verified":False}
