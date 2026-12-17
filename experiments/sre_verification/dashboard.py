"""Loopback-only development dashboard; no external model calls."""
import json
from pathlib import Path
from collections import Counter
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, FileResponse
from negative_pipeline import run_controls
from incident_report import write_report

app=FastAPI(title="Readback SRE local pilot",docs_url=None,redoc_url=None,openapi_url=None)
ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"

@app.middleware("http")
async def local_only(request:Request,call_next):
    from fastapi.responses import JSONResponse
    if request.headers.get("host") not in {"127.0.0.1:8766","localhost:8766"}:
        return JSONResponse({"error":"Local host required"},status_code=403)
    if request.method=="POST" and request.headers.get("origin") not in {"http://127.0.0.1:8766","http://localhost:8766"}:
        return JSONResponse({"error":"Local origin required"},status_code=403)
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    return response

def case_path(i):
    if i not in (1,2,3): raise HTTPException(404)
    rows=json.loads((DATA/"vault"/"pilot_manifest.json").read_text(encoding="utf-8"))["cases"]
    dev=[r for r in rows if r["split"]=="development"]
    if len(dev)!=3: raise HTTPException(503,"Invalid development manifest")
    key=dev[i-1]["opaque_id"]
    if len(key)!=64 or any(c not in "0123456789abcdef" for c in key): raise HTTPException(503)
    return DATA/"sandbox"/key

@app.get("/",response_class=HTMLResponse)
def home():
    return (ROOT/"dashboard.html").read_text(encoding="utf-8")

@app.post("/api/cases/{i}/run")
def run(i:int):
    out=run_controls(case_path(i))
    write_report(out,DATA/"reports"/("case-"+str(i)))
    return out

@app.get("/api/cases/{i}/report/{fmt}")
def download(i:int,fmt:str):
    case_path(i)
    if fmt not in ("html","json"): raise HTTPException(404)
    path=DATA/"reports"/("case-"+str(i))/("report."+fmt)
    if not path.is_file(): raise HTTPException(404,"Run investigation first")
    return FileResponse(path,filename="readback-case-"+str(i)+"."+fmt)


@app.get("/api/status")
def status():
    from budget_controller import Budget
    ledger=DATA/"vault"/"budget.db"
    reserved=None
    ledger_state="uninitialized"
    if ledger.exists() or ledger.with_name(ledger.name+".initialized").exists():
        try:
            reserved=Budget(ledger).reserved()
            ledger_state="ready"
        except (PermissionError,OSError,ValueError):
            ledger_state="blocked"
    else:
        reserved=0
    return {"ledger_state":ledger_state,"reserved_microdollars":reserved,"operating_cap_microdollars":Budget.OPERATING_CAP,"hard_cap_microdollars":Budget.HARD_CAP,"external_models_enabled":False}

@app.get("/api/cases/{i}/review")
def review(i:int):
    import hashlib
    from secure_gateway import payload
    case=case_path(i)
    data=payload(case)
    # Dashboard never receives host signing keys or grants external authorization.
    approved=False
    return {"payload":json.loads(data),"sha256":hashlib.sha256(data).hexdigest(),"approved":approved,"approval_method":"Signed host authorization required; external calls disabled"}

@app.get("/api/cases/{i}/diagnostics")
def diagnostics(i:int):
    from diagnostics import inspect_case
    return inspect_case(case_path(i))

@app.get("/api/cases/{i}/log-findings")
def log_findings(i:int):
    from sandbox import check
    from log_findings import findings
    case=case_path(i)
    check(case)
    return {"local_only":True,"findings":findings(json.loads((case/"logs.json").read_text(encoding="utf-8")))}

@app.get("/api/cases/{i}/analysis")
def analysis(i:int):
    from incident_analysis import analyze
    return analyze(case_path(i))

if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8766)
