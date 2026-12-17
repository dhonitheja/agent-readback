"""Loopback-only development dashboard; no external model calls."""
import json
import secrets
import threading
import hmac
from fastapi.responses import JSONResponse, RedirectResponse
from pathlib import Path
from collections import Counter
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, FileResponse
from negative_pipeline import run_controls
from incident_report import write_report

app=FastAPI(title="Readback SRE local pilot",docs_url=None,redoc_url=None,openapi_url=None)
ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"
SESSION_TOKEN=secrets.token_urlsafe(32)
RUN_LOCK=threading.Lock()

@app.middleware("http")
async def local_only(request:Request,call_next):
    host=request.headers.get("host")
    origin=request.headers.get("origin")
    if host not in {"127.0.0.1:8766","localhost:8766"}:
        response=JSONResponse({"error":"Local host required"},status_code=403)
    elif request.method=="POST" and origin!="http://"+host:
        response=JSONResponse({"error":"Local origin required"},status_code=403)
    elif request.url.path=="/login" and request.method=="POST":
        response=await call_next(request)
    elif not hmac.compare_digest(request.cookies.get("readback_session","").encode(),SESSION_TOKEN.encode()):
        if request.url.path=="/" and request.method=="GET":
            response=HTMLResponse('<!doctype html><title>Readback login</title><h1>Readback SRE</h1><form method="post" action="/login"><label>Session token <input name="token" type="password" required></label><button>Sign in</button></form>')
        else:
            response=JSONResponse({"error":"Session required"},status_code=401)
    else:
        response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="same-origin"
    response.headers["Content-Security-Policy"]="default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    return response

@app.post("/login")
async def login(request:Request):
    from urllib.parse import parse_qs
    if request.headers.get("content-type","").split(";")[0]!="application/x-www-form-urlencoded":
        raise HTTPException(415)
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>1024: raise HTTPException(413)
    try:
        token=parse_qs(raw.decode("ascii"),max_num_fields=2).get("token",[""])[0]
    except (ValueError,UnicodeError):
        raise HTTPException(400)
    if not hmac.compare_digest(token.encode(),SESSION_TOKEN.encode()):
        raise HTTPException(401,"Invalid session token")
    response=RedirectResponse("/",status_code=303)
    response.set_cookie("readback_session",SESSION_TOKEN,httponly=True,samesite="strict",path="/")
    return response

@app.get("/dashboard.js")
def javascript():
    return FileResponse(ROOT/"dashboard.js",media_type="application/javascript")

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
    if not RUN_LOCK.acquire(blocking=False): raise HTTPException(409,"Investigation already running")
    try:
        out=run_controls(case_path(i))
        write_report(out,DATA/"reports"/("case-"+str(i)))
        return out
    finally:
        RUN_LOCK.release()

@app.post("/api/cases/{i}/isolated-run")
def isolated_run(i:int):
    from isolated_controls import execute
    import subprocess
    case=case_path(i)
    if not RUN_LOCK.acquire(blocking=False): raise HTTPException(409,"Investigation already running")
    try:
        out=execute(DATA,case)
        write_report(out,DATA/"reports"/("case-"+str(i)))
        return out
    except (OSError,ValueError,subprocess.SubprocessError):
        raise HTTPException(503,"Isolated verification failed; check Docker and frozen dataset")
    finally:
        RUN_LOCK.release()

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

@app.post("/api/cases/{i}/import-review")
async def import_review(i:int,request:Request):
    from review_import import review_bytes
    from starlette.concurrency import run_in_threadpool
    case_path(i)
    if request.headers.get("content-type","").split(";")[0]!="application/json":
        raise HTTPException(415)
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>262144: raise HTTPException(413)
    if not RUN_LOCK.acquire(blocking=False): raise HTTPException(409)
    try:
        return await run_in_threadpool(review_bytes,DATA,i,bytes(raw))
    except (ValueError,TypeError,KeyError,RecursionError):
        raise HTTPException(400,"Invalid report or capture")
    except OSError:
        raise HTTPException(503,"Dataset unavailable or integrity check failed")
    finally:
        RUN_LOCK.release()

@app.post("/api/cases/{i}/grounded")
async def grounded_run(i:int,request:Request):
    from deterministic_workflow import investigate,compare_report
    from starlette.concurrency import run_in_threadpool
    case=case_path(i)
    if request.headers.get("content-type","").split(";")[0]!="application/json": raise HTTPException(415)
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>262144: raise HTTPException(413)
    if not RUN_LOCK.acquire(blocking=False): raise HTTPException(409)
    try:
        submitted=json.loads(raw)
        if submitted is not None and not isinstance(submitted,dict): raise ValueError("Invalid report")
        fresh=await run_in_threadpool(investigate,DATA,case)
        return fresh if submitted is None else compare_report(fresh,submitted)
    except (ValueError,TypeError,KeyError,RecursionError):
        raise HTTPException(400,"Invalid report or capture")
    except (OSError,RuntimeError):
        raise HTTPException(503,"Capture integrity or availability failure")
    finally:
        RUN_LOCK.release()

if __name__=="__main__":
    import uvicorn
    print("Local dashboard session token:",SESSION_TOKEN,flush=True)
    uvicorn.run(app,host="127.0.0.1",port=8766)
