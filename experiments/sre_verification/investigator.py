"""Deterministic mock, not an independent model or accuracy benchmark."""
def investigate(projected):
    rows=projected["observations"][:10]
    return {"mode":"mock","claims":[dict(row) for row in rows],
            "summary":"Snapshot observations only; root cause not established."}
