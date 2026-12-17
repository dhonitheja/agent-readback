"""Typed snapshot claims; no implicit temporal or causal inference."""
from dataclasses import dataclass
from enum import Enum

class Verdict(str, Enum):
    VERIFIED = "VERIFIED"
    LITERAL_PRESENT = "LITERAL_PRESENT"
    CONTRADICTED = "CONTRADICTED"
    UNSUPPORTED = "UNSUPPORTED"
    INSUFFICIENT_TELEMETRY = "INSUFFICIENT_TELEMETRY"
    NOT_VERIFIABLE = "NOT_VERIFIABLE"

@dataclass(frozen=True)
class Claim:
    namespace: str
    kind: str
    name: str
    predicate: str
    expected: str | int
    container: str | None = None
    uid: str | None = None
    time_scope: str = "snapshot"

    def __post_init__(self):
        if not all(isinstance(x, str) and x.strip() for x in
                   (self.namespace, self.kind, self.name, self.predicate)):
            raise ValueError("Explicit entity and predicate required")
        if type(self.expected) not in (str, int):
            raise ValueError("Expected string or integer")
