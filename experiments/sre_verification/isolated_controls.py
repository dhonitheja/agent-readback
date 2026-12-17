import json
import subprocess
from pathlib import Path
from freeze_development import verify

def execute(root,case):
    root,case=Path(root).resolve(),Path(case)
    verify(root,root/"vault"/"development-freeze.json")
    if case.is_symlink() or case.resolve().parent!=root/"sandbox":
        raise PermissionError("Only development captures allowed")
    result=subprocess.run(["docker","run","--rm","--network","none","--read-only",
        "--user","65532:65532","--cap-drop","ALL","--security-opt","no-new-privileges",
        "--memory","512m","--pids-limit","64","--cpus","1",
        "--mount",f"type=bind,source={case.resolve()},target=/sandbox,readonly",
        "readback-sre-controls"],capture_output=True,text=True,check=True,timeout=120)
    output=json.loads(result.stdout)
    verify(root,root/"vault"/"development-freeze.json")
    return output
