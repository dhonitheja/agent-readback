"""Literal log evidence, not causal or temporal inference."""
import re
from claims import Verdict

def verify_log(claim, document):
    def result(verdict, evidence=()):
        return {"verdict": verdict, "evidence": list(evidence)}
    if claim.predicate != "log_contains" or claim.kind != "LogStream":
        return result(Verdict.NOT_VERIFIABLE)
    if claim.time_scope != "snapshot" or claim.uid or claim.container:
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    if not isinstance(claim.expected,str) or not 8<=len(claim.expected.strip())<=512 or "\n" in claim.expected or "\r" in claim.expected:
        return result(Verdict.NOT_VERIFIABLE)
    if "/" in claim.namespace or (claim.namespace!="capture" and "/" in claim.name):
        return result(Verdict.NOT_VERIFIABLE)
    pattern=re.compile(r"(?<!\w)"+re.escape(claim.expected)+r"(?!\w)")
    # Explicit stream key; no guessing service identity from substring.
    key = claim.name if claim.namespace == "capture" else claim.namespace + "/" + claim.name
    value = document.get(key) if isinstance(document, dict) else None
    if isinstance(value, str):
        entries = [(None, value)]
    elif isinstance(value, list) and all(isinstance(x, str) for x in value):
        entries = list(enumerate(value))
    else:
        return result(Verdict.INSUFFICIENT_TELEMETRY)
    evidence = [{"file": "logs.json", "stream": key, "entry": index, "line": n,
                 "matched_literal": claim.expected}
                for index, entry in entries for n, line in enumerate(entry.splitlines(), 1)
                if pattern.search(line)]
    # Absence from captured logs does not establish absence of an event.
    return result(Verdict.LITERAL_PRESENT if evidence else Verdict.INSUFFICIENT_TELEMETRY, evidence)
