"""Positive UID-backed deployment ownership chains; missing links abstain."""
from claims import Verdict
from dependency_resolver import controlled_by

def verify_ownership(claim, captures):
    def result(v,e=()):
        return {"verdict":v,"evidence":list(e)}
    if claim.kind!="Deployment" or claim.predicate!="owns_pod":
        return result(Verdict.NOT_VERIFIABLE)
    if claim.uid or claim.container or claim.time_scope!="snapshot" or not isinstance(claim.expected,str):
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    def find(kind,name=None):
        return [c for c in captures if c["resource"].get("kind")==kind and
                c["resource"]["metadata"].get("namespace")==claim.namespace and
                (name is None or c["resource"]["metadata"].get("name")==name)]
    ds,ps,rs=find("Deployment",claim.name),find("Pod",claim.expected),find("ReplicaSet")
    # Multiple captures may represent different times; abstain rather than combine.
    if len(ds)!=1 or len(ps)!=1:
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    d,p=ds[0],ps[0]
    parents=[r for r in rs if controlled_by(p["resource"],r["resource"]) is True]
    if len(parents)!=1 or controlled_by(parents[0]["resource"],d["resource"]) is not True:
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    return result(Verdict.VERIFIED,[{"file":"k8s_states.json","command":c["command"],"item":c["item"]} for c in [d,parents[0],p]])
