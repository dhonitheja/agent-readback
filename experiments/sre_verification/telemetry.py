"""Read-only Kubernetes snapshot adapter. Unknown shapes fail conservatively."""
import json
from dataclasses import dataclass
from pathlib import Path
from sandbox import check

@dataclass(frozen=True)
class Resource:
    obj: dict
    pointer: str

def resources(document):
    def walk(value, pointer):
        if isinstance(value, dict):
            meta = value.get("metadata")
            if isinstance(meta, dict) and isinstance(meta.get("name"), str) and isinstance(value.get("kind"), str):
                yield Resource(value, pointer)
                return
            for key, child in value.items():
                yield from walk(child, pointer + "/" + key.replace("~", "~0").replace("/", "~1"))
        elif isinstance(value, list):
            for i, child in enumerate(value):
                yield from walk(child, pointer + "/" + str(i))
    return list(walk(document, ""))

def load_snapshot(directory):
    directory = Path(directory)
    check(directory)
    return resources(json.loads((directory / "k8s_states.json").read_text(encoding="utf-8")))
