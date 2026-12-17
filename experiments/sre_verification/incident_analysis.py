"""Descriptive within-capture screening, not causal inference."""
import csv
import math
import re
from statistics import median
from pathlib import Path
from diagnostics import inspect_case
from log_findings import findings
import json

def screen_metrics(path):
    path=Path(path)
    if not path.is_file(): return {"status":"missing","flags":[]}
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        fields=reader.fieldnames or []
        if "time" not in fields or len(fields)!=len(set(fields)):
            return {"status":"unsupported_schema","flags":[]}
        rows=list(reader)
    if len(rows)<12 or any(not r.get("time") for r in rows) or len({r["time"] for r in rows})!=len(rows):
        return {"status":"insufficient_samples","flags":[]}
    flags=[]
    evaluated=0
    skipped=[]
    for field in fields:
        if field=="time": continue
        try:
            if not all(re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?",r[field] or "") for r in rows): raise ValueError()
            values=[float(r[field]) for r in rows]
            if not all(math.isfinite(v) and abs(v)<=1e150 for v in values): raise ValueError()
        except (ValueError,TypeError,KeyError):
            skipped.append({"series":field,"reason":"invalid_numeric"})
            continue
        if re.search(r"(?:_total|_count|_counter)$",field,re.I) and all(a<=b for a,b in zip(values,values[1:])):
            skipped.append({"series":field,"reason":"monotonic_possible_counter"})
            continue
        center=median(values)
        mad=median(abs(v-center) for v in values)
        if mad<=0 and all(v==center for v in values):
            skipped.append({"series":field,"reason":"constant"})
            continue
        if mad==0 and sum(v!=center for v in values)>len(values)/4:
            skipped.append({"series":field,"reason":"low_variance_non_sparse"})
            continue
        evaluated+=1
        series_flags=[]
        for i,v in enumerate(values):
            score=0.6745*abs(v-center)/mad if mad>0 else None
            if (mad==0 and v!=center) or (score is not None and math.isfinite(score) and score>3.5):
                series_flags.append({"rank_score":score if score is not None else abs(v-center)/max(abs(center),1e-12),"series":field,"value":v,"median":center,"score":score,"direction":"above" if v>center else "below","method":"MAD" if mad>0 else "constant_baseline_departure","evidence":{"file":"metrics.csv","row":i+2,"column":field,"time":rows[i]["time"]}})
        flags.extend(sorted(series_flags,key=lambda x:-x["rank_score"])[:3])
    flags.sort(key=lambda x:-x["rank_score"])
    return {"status":"screened" if evaluated else "no_eligible_series","evaluated_series":evaluated,"skipped_series":skipped,"flag_count":len(flags),"flags":flags[:30],"method":"Within-capture median/MAD; raw units; not a healthy baseline"}

def analyze(case):
    case=Path(case)
    d=inspect_case(case)
    logs=findings(json.loads((case/"logs.json").read_text(encoding="utf-8")))
    metrics=screen_metrics(case/"metrics.csv")
    summary=[]
    for item in logs[:5]:
        summary.append({"finding":"Keyword matches in captured stream "+item["stream"],"counts":item["counts"],"evidence":item["evidence"],"recommendation":"Inspect referenced log entries and establish affected service identity and time window."})
    return {"local_only":True,"root_cause":"not_established","coverage":d["coverage"],"findings":summary,"metrics":metrics,"limitations":["Keyword matches may overlap and do not establish causation.","Metric flags are descriptive outliers, not confirmed incidents.","Missing telemetry does not establish health."]}
