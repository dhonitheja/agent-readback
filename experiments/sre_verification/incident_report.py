"""Local-only evidence reports. Never publish raw evidence without review."""
import json
from html import escape
from pathlib import Path

def write_report(output,directory):
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    (directory/"report.json").write_text(json.dumps(output,indent=2),encoding="utf-8")
    rows=[]
    for entry in output["results"]:
        c,r=entry["claim"],entry["result"]
        rows.append("<tr><td>"+escape(str(c))+"</td><td>"+escape(str(r["verdict"]))+"</td><td><pre>"+escape(json.dumps(r,indent=2))+"</pre></td></tr>")
    html='<!doctype html><meta charset="utf-8"><title>Readback SRE</title><style>body{font:16px system-ui;margin:2rem;background:#f4f7fa;color:#17283b}table{width:100%;border-collapse:collapse;background:white}td,th{padding:12px;border:1px solid #ccd5df;text-align:left;vertical-align:top}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>Readback SRE — mock evaluation</h1><p>Local evidence only. Generated controls, not independent AI accuracy.</p><table><thead><tr><th>Claim</th><th>Verdict</th><th>Evidence</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table>'
    (directory/"report.html").write_text(html,encoding="utf-8")
