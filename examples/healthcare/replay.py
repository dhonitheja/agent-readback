"""Generate a portable replay of six synthetic booking checks."""
from html import escape
from pathlib import Path

from agent_readback import Claim, watch
from agent_readback.verifiers import FhirAppointmentVerifier
from .mock_fhir import MockFhirServer
from .tools import make_tools

CASES = {
    "wrong_time": ("Wrong date", "Confirm the correct date before rescheduling."),
    "duplicate": ("Duplicate booking", "Review both IDs before cancelling either booking."),
    "drop": ("Missing booking", "Check for delayed writes before retrying."),
    "wrong_practitioner": ("Wrong practitioner", "Route the mismatch to scheduling."),
    "offline": ("Read outage", "Retry the read without repeating the write."),
    "ok": ("Correct booking", "Send the booking confirmation."),
}
ARGS = dict(patient="Patient/1", practitioner="Practitioner/2",
            start="2027-01-04T15:00:00+00:00", end="2027-01-04T15:30:00+00:00")


def simulate(case: str) -> tuple[str, list[str], list[str]]:
    if case not in CASES:
        raise ValueError(case)
    server = MockFhirServer()
    server.fault = "ok" if case == "offline" else case
    claim = Claim("fhir.appointment.create", "DONE", {**ARGS, "status": "booked"})
    with server.client() as reader, server.client() as writer:
        with watch(FhirAppointmentVerifier(reader), claim) as check:
            result = make_tools(writer)["book_appointment"](**ARGS)
            if not result["ok"]:
                raise RuntimeError("Synthetic booking was rejected")
            server.down = case == "offline"
    records = [
        f'#{row["id"]} · {row["start"][:16]} UTC · {row["participant"][-1]["actor"]["reference"]}'
        for row in server.store["Appointment"].values() if not server.down
    ]
    return check.verdict.status.value, records, [f.detail for f in check.verdict.findings]


def render() -> str:
    panels = []
    for case, (title, action) in CASES.items():
        status, rows, findings = simulate(case)
        observed = "Read unavailable" if status == "unverified" else "No appointments"
        if rows:
            observed = "<br>".join(map(escape, rows))
        panels.append(f"""<details name="scenario" {'open' if not panels else ''}>
<summary><strong class="{status}">{status}</strong>{title}</summary>
<section><small>Recorded after the write</small><p>{observed}</p>
<p>{escape(' '.join(findings)) or 'One appointment matches the request.'}</p>
<b>Suggested next step</b> · {action}</section></details>""")
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Readback · Booking verification</title>
<style>
body{background:#f3f6f8;color:#162d43;font:16px/1.55 system-ui;margin:5vh auto;padding:0 5%;max-width:810px}
small,strong{font:bold 12px monospace;letter-spacing:1px;text-transform:uppercase}
h1{font-size:clamp(28px,5vw,46px);line-height:1.1;letter-spacing:-1px}
header{background:#102942;color:white;padding:24px;border-radius:14px;margin:24px 0}
header small{color:#77e5cd}details{background:white;border:1px solid #dae3ec;border-radius:12px;margin:10px 0}
summary,section{padding:18px}summary{cursor:pointer;font-weight:600}summary:hover{color:#1566af}
section{border-top:1px solid #dae3ec;overflow-wrap:anywhere}strong{float:right;padding:5px;border-radius:5px}
.failed{color:#a32540;background:#ffe6ec}.verified{color:#04604e;background:#d8faf1}
.unverified{color:#835000;background:#fff1c9}
</style><main><small>Readback / FHIR sandbox</small>
<h1>Did the booking actually happen?</h1>
Six synthetic replays. Every write returned success. Open a case to inspect the evidence.
<header><small>Agent said DONE · Expected one booking</small><br>
Patient/1 with Practitioner/2<br>04 Jan 2027 · 15:00–15:30 UTC · Previously empty calendar</header>
""" + "".join(panels) + "</main></html>"


if __name__ == "__main__":
    Path("docs/booking-demo.html").write_text(render(), encoding="utf-8")
