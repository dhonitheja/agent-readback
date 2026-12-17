"""Host-side review helpers; do not send findings or canaries to a model."""
import re

DISPOSITIONS={"false_positive","accepted_risk","removed"}

def validate_resolutions(finding_ids,resolutions):
    if not isinstance(resolutions,dict) or set(resolutions)!=set(finding_ids):
        raise PermissionError("Every finding needs a disposition")
    for row in resolutions.values():
        if not isinstance(row,dict) or set(row)!={"disposition","note"}:
            raise PermissionError("Invalid disposition schema")
        if not isinstance(row["disposition"],str) or row["disposition"] not in DISPOSITIONS:
            raise PermissionError("Unknown disposition")
        note=row["note"]
        if not isinstance(note,str) or not 20<=len(note.strip())<=2000:
            raise PermissionError("Substantive reviewer note required")
    return True

def scan_canaries(request,canaries):
    if not isinstance(request,bytes): raise TypeError("Expected exact request bytes")
    content=request.decode("utf-8").casefold()
    for value in canaries:
        if not isinstance(value,str) or not value.strip(): raise ValueError("Invalid canary")
        if re.search(r"(?<![\w])"+re.escape(value.casefold())+r"(?![\w])",content):
            raise PermissionError("Sensitive identifier detected")
    return True
