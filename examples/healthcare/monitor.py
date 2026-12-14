"""Local, single-process synthetic booking monitor."""
import os
from datetime import datetime, timezone

import httpx
from contextlib import nullcontext
from threading import Lock
from time import perf_counter
from uuid import uuid4

from flask import Flask, abort, request, send_from_directory

from agent_readback import Claim
from agent_readback.verifiers import FhirAppointmentVerifier, StripeRefundVerifier
from .mock_fhir import MockFhirServer
from .replay import ARGS, CASES
from .tools import make_tools


REFUNDS = {
    "refund_ok": ("Correct refund", "Refund confirmed."),
    "refund_wrong": ("Wrong amount", "Review the amount before issuing another refund."),
    "refund_duplicate": ("Duplicate refund", "Review both refund IDs with billing."),
    "refund_missing": ("Missing refund", "Check settlement history before retrying."),
    "refund_pending": ("Pending refund", "Wait for settlement before confirming."),
}


def refund_check(case: str):
    rows = []
    expected = dict(payment_intent="pi_demo", amount=2500, currency="usd")
    claim = Claim("stripe.refund.create", "DONE", expected)

    def read(request):
        return httpx.Response(200, json={"data": rows, "has_more": False})

    with httpx.Client(transport=httpx.MockTransport(read), base_url="https://stripe.test") as client:
        verifier = StripeRefundVerifier(client)
        before = verifier.snapshot(claim)
        count = {"refund_missing": 0, "refund_duplicate": 2}.get(case, 1)
        for i in range(count):
            rows.append(dict(expected, id=f"re_{i+1}", charge="ch_demo",
                             amount=3500 if case == "refund_wrong" else 2500,
                             status="pending" if case == "refund_pending" else "succeeded"))
        return claim, verifier.check(claim, before)


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.update(TRUSTED_HOSTS=["localhost", "127.0.0.1"], MAX_CONTENT_LENGTH=1024)
    lock = Lock()
    runs = {}
    tracer = None
    if os.getenv("READBACK_TRACE") == "1":
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor, ConsoleSpanExporter

        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        tracer = provider.get_tracer("readback.demo")

    def record(event: dict) -> None:
        if url := os.getenv("READBACK_DEMO_DATABASE"):
            import psycopg
            from psycopg.types.json import Jsonb

            with psycopg.connect(url, connect_timeout=3) as db:
                db.execute("CREATE TABLE IF NOT EXISTS demo_events "
                           "(created_at timestamptz DEFAULT now(), event jsonb NOT NULL)")
                db.execute("INSERT INTO demo_events(event) VALUES (%s)", (Jsonb(event),))

    @app.get("/")
    def home():
        return send_from_directory(app.root_path, "monitor.html")

    @app.get("/runs")
    def history():
        with lock:
            return {"cases": CASES | REFUNDS, "runs": [v[0] for v in reversed(runs.values())]}, {
                "Cache-Control": "no-store"}

    @app.post("/run/<case>")
    @app.post("/approve/<key>")
    def execute(case=None, key=None):
        if request.headers.get("X-Readback") != "demo":
            abort(403)
        with lock, (tracer.start_as_current_span("approve" if key else "book")
                    if tracer else nullcontext()) as span:
            start = perf_counter()
            claim = Claim("fhir.appointment.create", "DONE", {**ARGS, "status": "booked"})
            if key:
                if key not in runs:
                    abort(404)
                previous, server, before = runs[key]
                if not previous["action"]:
                    abort(409)
                case = previous["case"]
            else:
                if case not in CASES and case not in REFUNDS:
                    abort(404)
                key = uuid4().hex
                server = MockFhirServer()
            if case in REFUNDS:
                claim, verdict = refund_check(case)
                server = before = None
            else:
                with server.client() as reader, server.client() as writer:
                    verifier = FhirAppointmentVerifier(reader)
                    if case and key not in runs:
                        before = verifier.snapshot(claim)
                        server.fault = "ok" if case == "offline" else case
                        result = make_tools(writer)["book_appointment"](**ARGS)
                        if not result["ok"]:
                            abort(502)
                        server.down = case == "offline"
                        server.fault = "ok"
                    else:
                        server.down = False
                        if case == "drop" and verifier.snapshot(claim) == set():
                            if not make_tools(writer)["book_appointment"](**ARGS)["ok"]:
                                abort(502)
                    verdict = verifier.check(claim, before)
            action = ""
            if key not in runs:
                if case == "drop" and verdict.status.value == "failed":
                    action = "Approve one booking retry"
                if case == "offline" and verdict.status.value == "unverified":
                    action = "Restore reads and recheck"
            event = dict(at=datetime.now(timezone.utc).isoformat(),
                         expected=claim.expected, observed=verdict.observed,
                         prior=previous if key in runs else None,
                         id=key, case=case, status=verdict.status.value,
                         details=[f.detail for f in verdict.findings], action=action,
                         original=runs[key][0]["status"] if key in runs else None,
                         ms=round((perf_counter()-start)*1000, 2))
            if span:
                span.set_attribute("scenario.case", case)
                span.set_attribute("verification.status", event["status"])
            record(event)
            runs[key] = (event, server, before)
            if len(runs) > 100:
                del runs[next(iter(runs))]
            return event

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=8765)
