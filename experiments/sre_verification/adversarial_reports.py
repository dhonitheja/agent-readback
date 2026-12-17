"""Generated adversarial controls, not independent benchmark accuracy."""
import json
from pathlib import Path
from freeze_development import verify
from secure_gateway import project_with_mapping
from reliable_review import review
from narrative_review import inspect_narrative

def run(case):
    payload,aliases=project_with_mapping(json.loads((case/"k8s_states.json").read_text(encoding="utf-8")))
    rows=payload["observations"]
    controls=[]
    for row in rows:
        p,v=row["predicate"],row["value"]
        if p not in {"pod_restart_count","display_status","container_ready"}: continue
        if sum(r["entity"]==row["entity"] and r["predicate"]==p for r in rows)!=1: continue
        wrong=(v+1 if v<1000000 else v-1) if type(v) is int else ("False" if v=="True" else "True") if p=="container_ready" else ("Pending" if v=="Running" else "Running")
        controls.append(({**row,"value":wrong},"CONTRADICTED"))
        if len(controls)>=20: break
    controls.extend([({"entity":"entity_999999","predicate":"phase","value":"Running"},"INVALID_CLAIM"),
                     ({"entity":"entity_1","predicate":"root_cause","value":"network"},"INVALID_CLAIM")])
    results=review(case,{"claims":[r for r,_ in controls]},aliases)["results"]
    checks=[]
    for result,(_,expected) in zip(results,controls):
        actual=result["result"]["verdict"]
        checks.append({"expected":expected,"actual":actual,"pass":actual==expected,"claim":result["claim"]})
    narrative=inspect_narrative(case,{"summary":"The network caused the outage. All pods are healthy."},aliases,rows)
    narrative_pass=all(a["status"]=="UNPARSED" for a in narrative["assertions"]) and not narrative["report_verified"]
    return {"checks":checks,"passed":sum(c["pass"] for c in checks),"total":len(checks),
            "false_verified":sum(c["actual"]=="VERIFIED" for c in checks),"unknown_narrative_abstains":narrative_pass}

if __name__=="__main__":
    root=Path("data")
    freeze=root/"vault"/"development-freeze.json"
    verify(root,freeze)
    outputs=[run(case) for case in sorted((root/"sandbox").iterdir())]
    verify(root,freeze)
    print(json.dumps(outputs,indent=2,default=lambda x:x.value))
    raise SystemExit(0 if all(o["passed"]==o["total"] and o["unknown_narrative_abstains"] for o in outputs) else 1)
