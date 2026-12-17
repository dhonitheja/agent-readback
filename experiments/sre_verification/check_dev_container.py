"""Mount only development captures into the existing nonroot checker."""
import json
import re
import subprocess
from pathlib import Path

def main():
    root=Path("data").resolve()
    rows=json.loads((root/"vault"/"pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    keys={r["opaque_id"] for r in rows if r["split"]=="development"}
    sandbox=root/"sandbox"
    if len(keys)!=3 or {p.name for p in sandbox.iterdir()}!=keys:
        raise ValueError("Development sandbox must contain exactly three cases")
    for key in sorted(keys):
        case=sandbox/key
        if not re.fullmatch("[0-9a-f]{64}",key) or case.is_symlink() or not case.is_dir():
            raise ValueError("Invalid development case")
        subprocess.run(["docker","run","--rm","--network","none","--read-only",
                        "--cap-drop","ALL","--security-opt","no-new-privileges",
                        "--memory","512m","--pids-limit","64",
                        "--mount",f"type=bind,source={case},target=/sandbox,readonly",
                        "readback-sre-pilot"],check=True)
    print("Three isolated development integrity checks passed")
if __name__=="__main__": main()
