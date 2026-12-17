"""Snapshot selector checks, not endpoint health or causal inference."""
from claims import Verdict
from dependency_resolver import service_selects

def verify_config(claim, captures):
    def result(v, evidence=()):
        return {"verdict": v, "evidence": list(evidence)}
    if claim.kind != "Service" or claim.predicate != "selects_pod":
        return result(Verdict.NOT_VERIFIABLE)
    if claim.time_scope != "snapshot" or claim.uid or claim.container or not isinstance(claim.expected,str):
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    def matching(kind,name):
        return [c for c in captures if c["resource"].get("kind")==kind
                and c["resource"]["metadata"].get("namespace")==claim.namespace
                and c["resource"]["metadata"].get("name")==name]
    services, pods = matching("Service",claim.name), matching("Pod",claim.expected)
    if not services or not pods:
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    outcomes = {service_selects(s["resource"],p["resource"]) for s in services for p in pods}
    if outcomes not in ({True},{False}):
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    evidence = [{"file":"k8s_states.json","command":c["command"],"item":c["item"]}
                for c in services+pods]
    return result(Verdict.VERIFIED if outcomes=={True} else Verdict.CONTRADICTED,evidence)
