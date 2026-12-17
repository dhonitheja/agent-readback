"""Deterministic snapshot verifier. Missing evidence is not contradiction."""
from dataclasses import dataclass
from claims import Claim, Verdict
from entities import resolve

@dataclass(frozen=True)
class Evidence:
    file: str
    pointer: str
    observed: str | int

@dataclass(frozen=True)
class Result:
    verdict: Verdict
    reason: str
    evidence: Evidence | None = None

def verify(claim: Claim, resources):
    if claim.predicate == "future_prevention":
        return Result(Verdict.NOT_VERIFIABLE, "Future outcome cannot be established by snapshot")
    if claim.predicate == "root_cause":
        return Result(Verdict.UNSUPPORTED, "Causal inference requires corroboration")
    if claim.time_scope != "snapshot":
        return Result(Verdict.INSUFFICIENT_TELEMETRY, "Temporal coverage not established")
    supported = {("Pod", "phase"): str, ("Pod", "restart_count"): int,
                 ("Pod", "waiting_reason"): str, ("Pod", "last_termination_reason"): str,
                 ("Deployment", "unavailable_replicas"): int}
    expected_type = supported.get((claim.kind, claim.predicate))
    if expected_type is None:
        return Result(Verdict.NOT_VERIFIABLE, "Predicate not implemented")
    if type(claim.expected) is not expected_type:
        raise ValueError("Claim value type does not match predicate")
    resource = resolve(resources, claim)
    missing = Result(Verdict.INSUFFICIENT_TELEMETRY, "Missing or ambiguous resource or status")
    if resource is None:
        return missing
    status = resource.obj.get("status")
    if not isinstance(status, dict):
        return missing
    path = "/status"
    if claim.predicate in ("phase", "unavailable_replicas"):
        key = "phase" if claim.predicate == "phase" else "unavailableReplicas"
        observed = status.get(key)
        path += "/" + key
    else:
        statuses = status.get("containerStatuses")
        if not isinstance(statuses, list) or not claim.container:
            return missing
        matches = [(i, s) for i, s in enumerate(statuses)
                   if isinstance(s, dict) and s.get("name") == claim.container]
        if len(matches) != 1:
            return missing
        i, s = matches[0]
        path += "/containerStatuses/" + str(i)
        keys = {"restart_count": ["restartCount"], "waiting_reason": ["state", "waiting", "reason"],
                "last_termination_reason": ["lastState", "terminated", "reason"]}[claim.predicate]
        observed = s
        for key in keys:
            observed = observed.get(key) if isinstance(observed, dict) else None
            path += "/" + key
    if type(observed) is not expected_type:
        return missing
    verdict = Verdict.VERIFIED if observed == claim.expected else Verdict.CONTRADICTED
    return Result(verdict, "Exact snapshot comparison", Evidence("k8s_states.json", resource.pointer + path, observed))
