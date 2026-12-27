"""Production-readiness regressions: paths where a claim could be `verified` when it
is not, or where a verifier error could break the agent or lose the evidence record."""

import asyncio
import json

import httpx
import pytest

from agent_readback import Claim, EvidenceLog, Finding, FindingKind, Status, Verdict, compare_fields, recheck, watch, watched
from agent_readback.verifiers import FhirAppointmentVerifier, StripeRefundVerifier

from .conftest import DOCTOR, END, LATER, LATER_END, PATIENT, START, create_claim
from .test_stripe_sql_alerts import REFUND, MockStripe, stripe_run


def kinds(verdict):
    return [finding.kind for finding in verdict.findings]


# -- core: a verifier that raises never breaks the agent or loses the record ----------------


class Exploding:
    def __init__(self, in_snapshot=False, in_check=False, returns=None):
        self.in_snapshot, self.in_check, self.returns, self.checks = in_snapshot, in_check, returns, 0

    def snapshot(self, claim):
        if self.in_snapshot:
            raise TypeError("snapshot bug")
        return "before"

    def check(self, claim, before):
        self.checks += 1
        if self.in_check:
            raise TypeError("check bug")
        return self.returns


PROBE = Claim("demo.action", "", {"id": "1"})


def test_a_check_that_raises_is_unverified_and_logged(tmp_path):
    log = EvidenceLog(tmp_path / "log.jsonl")
    with watch(Exploding(in_check=True), PROBE, log) as w:
        pass
    assert w.verdict.status is Status.UNVERIFIED and kinds(w.verdict) == [FindingKind.UNREACHABLE]
    assert "TypeError" in w.verdict.findings[0].detail
    assert len(log.records()) == 1


def test_a_check_that_raises_does_not_replace_the_agents_own_exception():
    with pytest.raises(RuntimeError, match="agent crashed"):
        with watch(Exploding(in_check=True), PROBE) as w:
            raise RuntimeError("agent crashed")
    assert w.verdict.status is Status.UNVERIFIED


def test_a_snapshot_that_raises_still_lets_the_agent_run_and_is_unverified():
    verifier, ran = Exploding(in_snapshot=True), []
    with watch(verifier, PROBE) as w:
        ran.append(True)
    assert ran == [True]
    assert w.verdict.status is Status.UNVERIFIED and "snapshot" in w.verdict.findings[0].detail
    assert verifier.checks == 0  # no trustworthy baseline, so nothing is compared against it


def test_a_check_that_returns_something_other_than_a_verdict_is_unverified():
    with watch(Exploding(returns={"status": "verified"}), PROBE) as w:
        pass
    assert w.verdict.status is Status.UNVERIFIED


def test_settle_retries_do_not_crash_on_a_raising_check():
    with watch(Exploding(in_check=True), PROBE, settle_attempts=3, sleep=lambda _: None) as w:
        pass
    assert w.verdict.status is Status.UNVERIFIED


def test_async_watched_with_a_raising_snapshot_still_returns_the_tool_result():
    verdicts = []

    async def tool():
        return "done"

    wrapped = watched(tool, Exploding(in_snapshot=True), lambda: PROBE, on_verdict=[verdicts.append])
    assert asyncio.run(wrapped()) == "done"
    assert [v.status for v in verdicts] == [Status.UNVERIFIED]


def test_a_said_function_that_raises_does_not_hide_a_finished_write(server, tools):
    verdicts = []

    def broken_said(result):
        raise KeyError("text")

    book = watched(
        tools["book_appointment"], FhirAppointmentVerifier(server.client()),
        lambda *a: create_claim(), said=broken_said, on_verdict=[verdicts.append],
    )
    assert book(PATIENT, DOCTOR, START, END)["ok"]
    assert [v.status for v in verdicts] == [Status.VERIFIED]
    assert "said() raised KeyError" in verdicts[0].claim.agent_said


def test_recheck_with_a_raising_verifier_stays_unverified():
    class Bad:
        def recheck(self, claim, observed):
            raise TypeError("bug")

    first = Verdict(Status.UNVERIFIED, PROBE, (), {"created": []})
    assert recheck(Bad(), first).status is Status.UNVERIFIED


# -- core: compare_fields ---------------------------------------------------------------


@pytest.mark.parametrize("want, have", [(1, True), (True, 1), (0, False), (False, 0), (False, None)])
def test_a_boolean_never_matches_a_number(want, have):
    assert compare_fields({"x": want}, {"x": have}) != []


@pytest.mark.parametrize("value", [True, False, 0, 1, 2.5, "a", None])
def test_equal_values_still_match(value):
    assert compare_fields({"x": value}, {"x": value}) == []


# -- FHIR -------------------------------------------------------------------------------


def test_booking_that_also_cancels_another_appointment_is_failed(server, tools):
    other = tools["book_appointment"](PATIENT, DOCTOR, LATER, LATER_END)["id"]
    with watch(FhirAppointmentVerifier(server.client()), create_claim()) as w:
        tools["book_appointment"](PATIENT, DOCTOR, START, END)
        tools["cancel_appointment"](other)  # an unclaimed change to an existing appointment
    assert w.verdict.status is Status.FAILED and kinds(w.verdict) == [FindingKind.EXTRA_EFFECT]
    assert f"Appointment {other} was also changed" in w.verdict.findings[0].detail


def test_reschedule_that_also_moves_another_appointment_is_failed(server, tools):
    target = tools["book_appointment"](PATIENT, DOCTOR, START, END)["id"]
    other = tools["book_appointment"](PATIENT, DOCTOR, START, END)["id"]
    claim = Claim("fhir.appointment.update", "DONE", {"id": target, "patient": PATIENT, "start": LATER, "end": LATER_END})
    with watch(FhirAppointmentVerifier(server.client()), claim) as w:
        tools["reschedule_appointment"](target, LATER, LATER_END)
        tools["reschedule_appointment"](other, LATER, LATER_END)
    assert w.verdict.status is Status.FAILED and kinds(w.verdict) == [FindingKind.EXTRA_EFFECT]


def test_an_appointment_that_disappears_during_the_action_is_an_extra_effect(server, tools):
    other = tools["book_appointment"](PATIENT, DOCTOR, LATER, LATER_END)["id"]
    with watch(FhirAppointmentVerifier(server.client()), create_claim()) as w:
        tools["book_appointment"](PATIENT, DOCTOR, START, END)
        del server.store["Appointment"][other]  # e.g. a hard DELETE
    assert w.verdict.status is Status.FAILED
    assert [f.detail for f in w.verdict.findings] == [f"unclaimed Appointment {other} disappeared"]


def test_another_patients_appointments_are_not_extra_effects(server, tools):
    other = tools["book_appointment"]("Patient/9", DOCTOR, LATER, LATER_END)["id"]
    with watch(FhirAppointmentVerifier(server.client()), create_claim()) as w:
        tools["book_appointment"](PATIENT, DOCTOR, START, END)
        tools["cancel_appointment"](other)
    assert w.verdict.status is Status.VERIFIED


def test_a_set_snapshot_from_0_3_is_still_accepted(server, tools):
    verifier = FhirAppointmentVerifier(server.client())
    before = set(verifier.snapshot(create_claim()))
    tools["book_appointment"](PATIENT, DOCTOR, START, END)
    assert verifier.check(create_claim(), before).status is Status.VERIFIED


@pytest.mark.parametrize("bad_id", ["1/_history/1", "..", ".", "../Patient/1", "1?x=y", "", 1, None, "a" * 65])
def test_a_claim_id_that_is_not_a_fhir_id_is_unverified_and_never_requested(server, tools, bad_id):
    target = tools["book_appointment"](PATIENT, DOCTOR, START, END)["id"]
    tools["cancel_appointment"](target)  # an old version of it was `booked`, the current one is cancelled
    requested = []
    inner = server._handle

    def handle(request):
        requested.append(request.url.path)
        return inner(request)

    with httpx.Client(transport=httpx.MockTransport(handle), base_url="http://fhir.test/baseR4/") as client:
        claim = Claim("fhir.appointment.cancel", "DONE", {"id": bad_id, "patient": PATIENT})
        verifier = FhirAppointmentVerifier(client)
        assert verifier.snapshot(claim) is None
        assert verifier.check(claim, {}).status is Status.UNVERIFIED
    assert all(path == "/baseR4/Appointment" for path in requested)


def test_a_read_that_returns_a_different_appointment_is_unverified(server, tools):
    target = tools["book_appointment"](PATIENT, DOCTOR, START, END)["id"]
    decoy = tools["book_appointment"](PATIENT, DOCTOR, LATER, LATER_END)["id"]
    tools["cancel_appointment"](decoy)
    inner = server._handle

    def handle(request):  # a misrouting proxy answers every single read with the decoy
        if request.url.path.endswith(f"/Appointment/{target}"):
            return httpx.Response(200, json=server.store["Appointment"][decoy])
        return inner(request)

    with httpx.Client(transport=httpx.MockTransport(handle), base_url="http://fhir.test/baseR4/") as client:
        claim = Claim("fhir.appointment.cancel", "DONE", {"id": target, "patient": PATIENT})
        verifier = FhirAppointmentVerifier(client)
        verdict = verifier.check(claim, verifier.snapshot(claim))
    assert verdict.status is Status.UNVERIFIED and "returned" in verdict.findings[0].detail


@pytest.mark.parametrize("patient", ["", "   ", None, 7])
def test_a_claim_without_a_usable_patient_is_unverified_and_searches_nothing(patient):
    searched = []

    def handle(request):
        searched.append(str(request.url))
        return httpx.Response(200, json={"resourceType": "Bundle", "entry": []})

    with httpx.Client(transport=httpx.MockTransport(handle), base_url="https://fhir.test") as client:
        verifier = FhirAppointmentVerifier(client)
        claim = create_claim(patient=patient)
        assert verifier.snapshot(claim) is None
        assert verifier.check(claim, {}).status is Status.UNVERIFIED
    assert searched == []


# -- Stripe -----------------------------------------------------------------------------


def test_a_refund_waiting_on_the_customer_is_unverified_not_verified():
    verdict = stripe_run(lambda s: s.refund("pi_1", 2500, status="requires_action"))
    assert verdict.status is Status.UNVERIFIED and kinds(verdict) == [FindingKind.PENDING]


@pytest.mark.parametrize("status", [None, "", "processing", "SUCCEEDED"])
def test_a_refund_with_an_unknown_status_is_unverified_not_verified(status):
    verdict = stripe_run(lambda s: s.refund("pi_1", 2500, status=status))
    assert verdict.status is Status.UNVERIFIED


def test_canceled_refund_is_failed():
    verdict = stripe_run(lambda s: s.refund("pi_1", 2500, status="canceled"))
    assert verdict.status is Status.FAILED and [f.field for f in verdict.findings] == ["status"]


def test_recheck_verifies_a_refund_once_the_customer_has_acted():
    stripe = MockStripe()
    verifier = StripeRefundVerifier(stripe.client())
    with watch(verifier, REFUND) as w:
        stripe.refund("pi_1", 2500, status="requires_action")
    assert w.verdict.status is Status.UNVERIFIED
    stripe.refunds[-1]["status"] = "succeeded"
    assert recheck(verifier, json.loads(json.dumps(w.verdict.to_dict()))).status is Status.VERIFIED


def test_a_claim_naming_its_status_is_judged_on_that_status():
    claim = Claim(REFUND.action, "DONE", {**REFUND.expected, "status": "requires_action"})
    stripe = MockStripe()
    with watch(StripeRefundVerifier(stripe.client()), claim) as w:
        stripe.refund("pi_1", 2500, status="requires_action")
    assert w.verdict.status is Status.VERIFIED


@pytest.mark.parametrize("payment_intent", ["", " ", None, 5])
def test_a_claim_without_a_usable_payment_intent_is_unverified_and_lists_nothing(payment_intent):
    listed = []

    def handle(request):  # would answer with refunds for every payment on the account
        listed.append(str(request.url))
        return httpx.Response(200, json={"data": [], "has_more": False})

    with httpx.Client(transport=httpx.MockTransport(handle), base_url="https://stripe.test") as client:
        claim = Claim(REFUND.action, "DONE", {**REFUND.expected, "payment_intent": payment_intent})
        with watch(StripeRefundVerifier(client), claim) as w:
            pass
    assert w.verdict.status is Status.UNVERIFIED and listed == []


def test_two_same_amount_refunds_for_one_claim_are_a_double_refund_whichever_is_listed_first():
    for order in ((0, 1), (1, 0)):
        stripe = MockStripe()
        with watch(StripeRefundVerifier(stripe.client()), REFUND) as w:
            stripe.refund("pi_1", 2500)
            stripe.refund("pi_1", 2500)
            stripe.refunds[-2:] = [stripe.refunds[-2:][i] for i in order]
        assert w.verdict.status is Status.FAILED and kinds(w.verdict) == [FindingKind.EXTRA_EFFECT]


# -- evidence log -----------------------------------------------------------------------


def _verdict(n=1):
    return Verdict(Status.VERIFIED, Claim("demo.action", "DONE", {"n": n}), ())


def test_a_tampered_log_is_never_extended(tmp_path):
    path = tmp_path / "log.jsonl"
    log = EvidenceLog(path)
    log.append(_verdict(1))
    log.append(_verdict(2))
    lines = path.read_text().splitlines()
    record = json.loads(lines[0])
    record["body"]["status"] = "failed"
    path.write_text(json.dumps(record) + "\n" + lines[1] + "\n")
    with pytest.raises(ValueError, match="refusing to append"):
        EvidenceLog(path).append(_verdict(3))
    assert len(path.read_text().splitlines()) == 2


def test_a_keyed_log_is_never_extended_without_its_key_or_with_another(tmp_path, monkeypatch):
    monkeypatch.delenv("READBACK_LOG_KEY", raising=False)
    path = tmp_path / "log.jsonl"
    EvidenceLog(path, key="right").append(_verdict(1))
    with pytest.raises(ValueError, match="key this log does not have"):
        EvidenceLog(path).append(_verdict(2))
    with pytest.raises(ValueError, match="refusing to append"):
        EvidenceLog(path, key="wrong").append(_verdict(2))
    EvidenceLog(path, key="right").append(_verdict(2))
    assert EvidenceLog(path, key="right").verify_chain() == (True, None)


def test_a_finding_detail_with_personal_data_is_still_redacted(tmp_path):
    log = EvidenceLog(tmp_path / "log.jsonl")
    finding = Finding(FindingKind.UNREACHABLE, "could not read https://fhir.test/Appointment?patient=Patient/123")
    log.append(Verdict(Status.UNVERIFIED, PROBE, (finding,)))
    assert "Patient/123" not in (tmp_path / "log.jsonl").read_text()
