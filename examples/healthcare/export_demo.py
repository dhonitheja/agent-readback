"""Export synthetic verifier results for a browser-only portfolio demo."""
import json
import os
from pathlib import Path

from .monitor import create_app


def build():
    if os.getenv("READBACK_DEMO_DATABASE"):
        raise RuntimeError("Unset READBACK_DEMO_DATABASE before exporting")
    client = create_app().test_client()
    cases = client.get("/runs").json["cases"]
    samples = {}
    for case in cases:
        event = client.post("/run/" + case, headers={"X-Readback": "demo"}).json
        samples[case] = [event]
        if event["action"]:
            samples[case].append(client.post("/approve/" + event["id"], headers={"X-Readback": "demo"}).json)
    page = Path(__file__).with_name("monitor.html").read_text(encoding="utf-8")
    start = page.index("async function refresh")
    script = """
const samples=SAMPLES;
data.cases=CASES;
let seq=0;
function replay(k){
 const r={...samples[k][0],id:String(++seq).padStart(6,'0'),at:new Date().toISOString()};
 data.runs.unshift(r);data.runs.length=Math.min(data.runs.length,100);
}
function refresh(path){
 const [,op,key]=path.split('/');
 if(op==='run')replay(key);
 else {
 const r=data.runs.find(x=>x.id===key);
 if(!r?.action)return;
 Object.assign(r,samples[r.case][1],{id:key,prior:{...r},at:new Date().toISOString()});
 }
 $('search').value=$('filter').value='';draw();
 if(op==='run')$('log').firstChild.open=true;
}
$('notice').textContent='Interactive replay · Synthetic data';
$('run').disabled=false;
$('run').onclick=()=>refresh('/run/'+$('case').value);
options();['ok','refund_wrong','refund_pending','drop'].forEach(replay);draw();
</script></html>
"""
    return (page[:start].replace("Run scenario", "Replay scenario")
            .replace("Synthetic records only · No real appointments or charges",
                     "Recorded verifier results · Times show local replay activity · No live transactions")
            + script.replace("SAMPLES", json.dumps(samples)).replace("CASES", json.dumps(cases)))


if __name__ == "__main__":
    Path("docs/index.html").write_text(build(), encoding="utf-8")
