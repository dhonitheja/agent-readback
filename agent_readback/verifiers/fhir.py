"""Read-back verifier for FHIR R4 Appointment resources.

Actions:
  fhir.appointment.create   expected: patient (required), practitioner, start, end, status
  fhir.appointment.update   expected: id and patient (required), plus the fields that must hold
  fhir.appointment.cancel   expected: id and patient (required); status must be "cancelled"

For every action, any Appointment for the same patient that appears, changes or
disappears during the action and was not claimed is reported as an extra effect.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import httpx

from ..core import Claim, Finding, FindingKind, Status, Verdict, compare_fields

CREATE = "fhir.appointment.create"
UPDATE = "fhir.appointment.update"
CANCEL = "fhir.appointment.cancel"
MAX_PAGES = 20
FHIR_ID = re.compile(r"^[A-Za-z0-9\-.]{1,64}$")  # FHIR R4 id datatype


def _appointment_id(value: Any) -> str:
    # The id goes into the request path. An id like "1/_history/2" would read an old
    # version and ".." would walk out of /Appointment, so anything else is a read error.
    if not isinstance(value, str) or not FHIR_ID.fullmatch(value) or not value.strip("."):
        raise ValueError(f"claim id {value!r} is not a valid FHIR id")
    return value


def _patient_reference(expected: dict[str, Any]) -> str:
    patient = expected["patient"]
    # An empty search parameter can match every patient on some servers.
    if not isinstance(patient, str) or not patient.strip():
        raise ValueError("claim patient is not a non-empty reference")
    return patient


def normalize_instant(value: Any) -> Any:
    """Put timezone-aware ISO timestamps in one UTC form so equal instants compare equal."""
    if not isinstance(value, str):
        return value
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    if parsed.tzinfo is None:
        return value  # a time with no zone is ambiguous; compared as written: it matches only identical text
    try:
        return parsed.astimezone(timezone.utc).isoformat()
    except OverflowError:
        return value  # e.g. year 1 at +01:00 has no UTC form; compared as written: it matches only identical text


def _object(value: Any, what: str) -> dict[str, Any]:
    # Server JSON is untrusted: a wrong shape is a read error (unverified), never a crash.
    if not isinstance(value, dict):
        raise ValueError(f"malformed FHIR response: {what} is not an object")
    return value


def _array(value: Any, what: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"malformed FHIR response: {what} is not a list")
    return value


def flatten_appointment(resource: dict[str, Any]) -> dict[str, Any]:
    """Reduce a FHIR Appointment to the flat fields a claim can assert on."""
    resource = _object(resource, "Appointment")
    if resource.get("resourceType") != "Appointment":  # e.g. an OperationOutcome sent with HTTP 200
        raise ValueError("malformed FHIR response: resource is not an Appointment")
    if not isinstance(resource.get("id"), str) or not resource["id"].strip():
        # A stored resource always has an id; keying by position would let an old entry look new.
        raise ValueError("malformed FHIR response: Appointment.id is missing or not a string")
    flat: dict[str, Any] = {
        "id": resource.get("id"),
        "status": resource.get("status"),
        "start": normalize_instant(resource.get("start")),
        "end": normalize_instant(resource.get("end")),
        "patient": None,
        "practitioner": None,
    }
    for participant in _array(resource.get("participant", []), "Appointment.participant"):
        actor = _object(participant, "participant").get("actor")
        actor = _object({} if actor is None else actor, "participant.actor")  # [] or "" is malformed, not absent
        reference = actor.get("reference", "")
        if not isinstance(reference, str):
            raise ValueError("malformed FHIR response: actor.reference is not a string")
        if reference.startswith("Patient/"):
            flat["patient"] = reference
        elif reference.startswith("Practitioner/"):
            flat["practitioner"] = reference
    return flat


def _normalized(expected: dict[str, Any]) -> dict[str, Any]:
    return {k: (normalize_instant(v) if k in ("start", "end") else v) for k, v in expected.items()}


class FhirAppointmentVerifier:
    def __init__(self, client: httpx.Client) -> None:
        # Pass a client built with read-only credentials that the agent does not have.
        self.client = client

    # -- reads -------------------------------------------------------------
    def _appointments(self, patient: str) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        url: str | None = "Appointment"
        params: dict[str, Any] | None = {"patient": patient, "_count": 200}
        for _ in range(MAX_PAGES):
            # HAPI can reuse a pre-write search bundle for the same query.
            response = self.client.get(url, params=params, headers={"Cache-Control": "no-cache"})
            response.raise_for_status()
            bundle = _object(response.json(), "search Bundle")
            if bundle.get("resourceType") != "Bundle":  # e.g. an OperationOutcome sent with HTTP 200
                raise ValueError("malformed FHIR response: search result is not a Bundle")
            for entry in _array(bundle.get("entry", []), "Bundle.entry"):
                entry = _object(entry, "Bundle.entry item")
                if _object(entry.get("search", {}), "Bundle.entry.search").get("mode") in ("include", "outcome"):
                    continue  # _include'd resources and server warnings are not search matches
                flat = flatten_appointment(entry["resource"])
                found[flat["id"]] = flat
            links = [_object(link, "Bundle.link item") for link in _array(bundle.get("link", []), "Bundle.link")]
            nexts = [link for link in links if link.get("relation") == "next"]
            url = nexts[0].get("url") if nexts else None
            if nexts and (not isinstance(url, str) or not url):
                # A next link we cannot follow means pages are unread: never treat that as complete.
                raise ValueError("malformed FHIR response: next link has no usable url")
            params = None
            if not url:
                break
            if url.startswith("/") and not url.startswith("//"):
                # An absolute path is relative to the server origin; httpx would append it to base_url's
                # path. join() parses it as a reference, so a #fragment or odd query cannot raise.
                url = str(self.client.base_url.join(url))
            self._same_origin(url)
        else:
            raise ValueError("FHIR pagination limit reached before all appointments were read")
        return found

    def _same_origin(self, url: str) -> None:
        # The client carries read-only credentials; never send them to a host the
        # server named in a paging link. A foreign next link means `unverified`.
        # Compare the URL httpx will actually send (after merging with base_url), so
        # forms like //host/x or https:host are judged by where they really go.
        try:
            target, base = self.client.build_request("GET", url).url, self.client.base_url
        except httpx.InvalidURL as error:  # not an HTTPError or ValueError; snapshot() must not crash
            raise ValueError(f"FHIR next link is not a valid URL: {error}") from None
        if (target.scheme, target.host, target.port) != (base.scheme, base.host, base.port):
            raise ValueError(f"FHIR next link points off the server: {target.scheme}://{target.host}")

    def _one(self, appointment_id: str) -> dict[str, Any] | None:
        appointment_id = _appointment_id(appointment_id)
        response = self.client.get(f"Appointment/{appointment_id}", headers={"Cache-Control": "no-cache"})
        if response.status_code in (404, 410):
            return None
        response.raise_for_status()
        current = flatten_appointment(response.json())
        if current["id"] != appointment_id:  # a redirect or proxy answered for another resource
            raise ValueError(f"asked for Appointment {appointment_id} but the server returned {current['id']}")
        return current

    # -- protocol ----------------------------------------------------------
    def snapshot(self, claim: Claim) -> dict[str, dict[str, Any]] | None:
        """The patient's appointments before the action, by id, or None if they could not be read."""
        try:
            if claim.action in (UPDATE, CANCEL):
                _appointment_id(claim.expected["id"])  # an unusable id cannot be checked afterwards either
            return self._appointments(_patient_reference(claim.expected))
        except (httpx.HTTPError, KeyError, ValueError):
            return None

    def check(self, claim: Claim, before: dict[str, dict[str, Any]] | set[str] | None) -> Verdict:
        # `before` is the snapshot: appointments by id. A set of ids (the 0.3 snapshot)
        # is still accepted; it can only reveal new appointments, not changed ones.
        if before is None:
            return self._unverified(claim, "no snapshot was taken before the action")
        expected = _normalized(claim.expected)
        try:
            now = self._appointments(_patient_reference(expected))
            created = [item for key, item in now.items() if key not in before]
            if claim.action == CREATE:
                return self._check_create(claim, expected, created, self._changes(before, now, None))
            if claim.action in (UPDATE, CANCEL):
                changed = self._changes(before, now, expected["id"])
                return self._check_existing(claim, expected, created, self._extras(created) + changed)
        except (httpx.HTTPError, KeyError, ValueError) as error:
            return self._unverified(claim, f"could not read the FHIR server: {error}")
        return self._unverified(claim, f"unknown action {claim.action!r}")

    # -- judgements --------------------------------------------------------
    def _check_create(
        self, claim: Claim, expected: dict[str, Any], created: list[dict[str, Any]], changed: list[Finding],
    ) -> Verdict:
        if not created:
            finding = Finding(FindingKind.MISSING, "no new Appointment exists for this patient")
            return Verdict(Status.FAILED, claim, (finding, *changed), {"created": []})
        ranked = sorted(created, key=lambda item: len(compare_fields(expected, item)))
        best, others = ranked[0], ranked[1:]
        findings = compare_fields(expected, best) + self._extras(others) + changed
        return self._verdict(claim, findings, {"created": created})

    def _check_existing(
        self, claim: Claim, expected: dict[str, Any], created: list[dict[str, Any]], side_effects: list[Finding],
    ) -> Verdict:
        current = self._one(expected["id"])
        if current is None:
            finding = Finding(FindingKind.MISSING, f"Appointment {expected['id']} no longer exists")
            return Verdict(Status.FAILED, claim, (finding, *side_effects), {"created": created})
        if claim.action == CANCEL:
            expected = {"id": expected["id"], "patient": expected["patient"], "status": "cancelled"}
        findings = compare_fields(expected, current) + side_effects
        return self._verdict(claim, findings, {"current": current, "created": created})

    @staticmethod
    def _extras(items: list[dict[str, Any]]) -> list[Finding]:
        return [
            Finding(FindingKind.EXTRA_EFFECT, f"unclaimed Appointment {item['id']} was also created", actual=item)
            for item in items
        ]

    @staticmethod
    def _changes(
        before: dict[str, dict[str, Any]] | set[str], now: dict[str, dict[str, Any]], claimed: str | None,
    ) -> list[Finding]:
        """Appointments the claim did not name that changed or disappeared during the action."""
        if not isinstance(before, dict):
            return []
        findings = []
        for key, old in before.items():
            if key == claimed:
                continue
            new = now.get(key)
            if new is None:
                findings.append(Finding(FindingKind.EXTRA_EFFECT, f"unclaimed Appointment {key} disappeared", actual=None))
            elif new != old:
                findings.append(Finding(FindingKind.EXTRA_EFFECT, f"unclaimed Appointment {key} was also changed", actual=new))
        return findings

    @staticmethod
    def _verdict(claim: Claim, findings: list[Finding], observed: dict[str, Any]) -> Verdict:
        status = Status.VERIFIED if not findings else Status.FAILED
        return Verdict(status, claim, tuple(findings), observed)

    @staticmethod
    def _unverified(claim: Claim, reason: str) -> Verdict:
        return Verdict(Status.UNVERIFIED, claim, (Finding(FindingKind.UNREACHABLE, reason),))
