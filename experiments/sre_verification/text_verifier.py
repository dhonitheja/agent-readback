"""Verify exact observations; conflicting captures are never silently resolved."""
from claims import Verdict
from kubectl_parser import parse
from dataclasses import asdict

def verify_text(claim, document):
    if claim.predicate == "root_cause":
        return {"verdict": Verdict.UNSUPPORTED, "evidence": []}
    if claim.time_scope != "snapshot" or claim.uid is not None:
        return {"verdict": Verdict.INSUFFICIENT_TELEMETRY, "evidence": []}
    supported = {"phase", "display_status", "ready_ratio", "pod_restart_count", "node",
                 "restart_count", "container_ready", "waiting_reason", "last_termination_reason"}
    if claim.kind != "Pod" or claim.predicate not in supported:
        return {"verdict": Verdict.NOT_VERIFIABLE, "evidence": []}
    matches = [o for o in parse(document) if (o.namespace, o.name, o.predicate, o.container)
               == (claim.namespace, claim.name, claim.predicate, claim.container)]
    values = {o.value for o in matches}
    if len(values) != 1:
        verdict = Verdict.INSUFFICIENT_TELEMETRY
    elif type(next(iter(values))) != type(claim.expected):
        raise ValueError("Claim value type mismatch")
    else:
        verdict = Verdict.VERIFIED if claim.expected in values else Verdict.CONTRADICTED
    return {"verdict": verdict, "evidence": [asdict(o) for o in matches]}
