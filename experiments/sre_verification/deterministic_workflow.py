import json
from freeze_development import verify
from diagnostic_evidence import collect, verify_signal
from grounded_renderer import render
from fallback_recommendations import recommend
from dependency_graph import inspect

def investigate(root,case):
    freeze=root/"vault"/"development-freeze.json"
    verify(root,freeze)
    rows=json.loads((root/"vault"/"pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    allowed={r["opaque_id"] for r in rows if r["split"]=="development"}
    if case.parent.resolve()!=(root/"sandbox").resolve() or case.name not in allowed or case.is_symlink():
        raise PermissionError("Development capture required")
    projection,evidence=collect(case)
    grounded=render([],projection,evidence,lambda row:verify_signal(case,row))
    topology=inspect(case,grounded['findings'])
    verify(root,freeze)
    return {"mode":"deterministic_development","model":None,"local_calls":0,"paid_api_calls":0,
            "dependency_analysis":topology,"grounded_report":grounded,"recommended_checks":recommend(grounded),
            "hypotheses":[],"rejected_hypotheses":[],"root_cause":"not_established",
            "independent_accuracy":None}

def compare_report(fresh,submitted):
    # Compare factual observations and evidence, never trust imported verdicts.
    g=submitted["grounded_report"]
    if not isinstance(g["findings"],list) or len(g["findings"])>100: raise ValueError("Invalid findings")
    expected=fresh["grounded_report"]["findings"]
    return {"fresh_report":fresh,"imported_findings_match":g["findings"]==expected,
            "imported_checks_match":submitted.get("recommended_checks")==fresh["recommended_checks"],
            "import_authenticated":False,"scope":"Comparison against selected frozen development capture; not proof of report origin."}
