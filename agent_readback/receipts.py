"""Receipts: a portable, signed record that a claimed outcome was read back.

A receipt says what was claimed, which system of record was read, what the
verdict was and when, and nothing else. It holds no identifiers, amounts,
times or agent text: identifiers appear only as keyed digests, so a receipt
can be handed to a buyer, a vendor or an auditor without handing over payment
or health data. See docs/receipts/ for the requirements and threat model.

Every receipt carries an HMAC-SHA256 under a receipt key (`key=` or the
`READBACK_RECEIPT_KEY` environment variable). The key is required, must be at
least 32 bytes, and must differ from the evidence-log and alert keys: anyone
who holds it can check receipts and can also make them.

For receipts that someone else must be able to check without being able to
make them, sign with Ed25519 as well (`signing_key=`, optional extra
`agent-readback[signatures]`): the receipt then carries `mac_alg: ed25519`
and verifies with the public key alone. The HMAC key still keys the digests.
A `ReceiptLog` with a signing key also signs each receipt's place in the log
(log format 2), so a public-key check catches a receipt that was swapped,
moved or dropped, and a published head catches dropped newest receipts.

    receipts = ReceiptLog("receipts.jsonl")         # key from READBACK_RECEIPT_KEY
    receipt = issue_receipt(verdict, receipts.key, outcome_id="fin-00412")
    receipts.append(receipt)
    verify_receipt(receipt.to_dict(), receipts.key)  # -> None when intact
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Iterable

from .alerts import ALERT_KEY_ENV, is_alert_key
from .core import FindingKind, Status, Verdict
from .evidence import KEY_ENV as LOG_KEY_ENV
from .evidence import KEY_REGISTRY_LOCK, EvidenceLog, is_log_key, note_receipt_key

RECEIPT_KEY_ENV = "READBACK_RECEIPT_KEY"
RECEIPT_VERSION = 1
MAC_ALG = "hmac-sha256"
SIG_ALG = "ed25519"
MIN_KEY_BYTES = 32
_MAC_DOMAIN = b"readback-receipt-v1:"
LOG_FORMAT = 2  # a record whose place in the log is signed; format 1 records carry no `place`
_PLACE_DOMAIN = b"readback-place-v2:"
PLACE_GENESIS = "0" * 64
_NO_LINK = object()  # stands for a broken link: equal to no `prev`, null included
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX128 = re.compile(r"^[0-9a-f]{128}$")
_OUTCOME_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")  # first character never a spreadsheet formula
_ACTION = re.compile(r"^[a-z0-9_]+(\.[a-z0-9_]+){1,4}$")
_RECEIPT_ID = re.compile(r"^rcpt_[0-9a-f]{32}$")

# Value-free descriptions of each read-back, so a receipt says where it looked
# without saying which customer it looked at.
QUERIES = {
    "stripe.refund.create": "GET /v1/refunds?payment_intent={subject}",
    "fhir.appointment.create": "GET Appointment?patient={subject}",
    "fhir.appointment.update": "GET Appointment/{subject}",
    "fhir.appointment.cancel": "GET Appointment/{subject}",
    "sql.row.insert": "SELECT ... WHERE key = {subject}",
    "sql.row.update": "SELECT ... WHERE key = {subject}",
}
# Which expected fields name the thing that was read (digested, never stored).
SUBJECT_FIELDS = {
    "stripe.refund.create": ("payment_intent",),
    "fhir.appointment.create": ("patient",),
    "fhir.appointment.update": ("id", "patient"),
    "fhir.appointment.cancel": ("id", "patient"),
}


class ReceiptVerdict(str, Enum):
    VERIFIED = "verified"          # the outcome is in the system of record; the only billable verdict
    MISSING = "missing"            # the claimed outcome is not there
    CONTRADICTED = "contradicted"  # something is there but it differs, is extra, or already backs another outcome
    PENDING = "pending"            # it is there but not settled yet; re-check later
    UNVERIFIABLE = "unverifiable"  # the system of record could not be read completely

    @classmethod
    def from_verdict(cls, verdict: Verdict) -> "ReceiptVerdict":
        kinds = {finding.kind for finding in verdict.findings}
        if verdict.status is Status.VERIFIED:
            return cls.VERIFIED
        if verdict.status is Status.FAILED:
            return cls.MISSING if FindingKind.MISSING in kinds else cls.CONTRADICTED
        return cls.PENDING if FindingKind.PENDING in kinds else cls.UNVERIFIABLE


_STRIPE_REFUND = "stripe.refund.create"
_UNSETTLED = frozenset({"pending", "requires_action"})


def _unsettled(verdict: Verdict) -> "ReceiptVerdict | None":
    """For a Stripe refund, the receipt verdict when the money has not settled; None when it has.

    A verifier judges whether the claim is true, so a claim of "pending" can
    verify. Billing needs more: only a refund Stripe shows as succeeded is
    billable, whichever path (reconcile or receipted()) issues the receipt.
    """
    if verdict.claim.action != _STRIPE_REFUND:
        return None
    observed = verdict.observed if isinstance(verdict.observed, dict) else {}
    items = [observed["matched"]] if "matched" in observed else observed.get("created")
    if not isinstance(items, list) or not items or not all(isinstance(item, dict) for item in items):
        return ReceiptVerdict.UNVERIFIABLE
    statuses = [item.get("status") for item in items]
    if all(status == "succeeded" for status in statuses):
        return None
    if any(isinstance(status, str) and status in _UNSETTLED for status in statuses):
        return ReceiptVerdict.PENDING
    return ReceiptVerdict.UNVERIFIABLE


class ReceiptKeyError(ValueError):
    """The receipt key is missing, too short, or also used for something else."""


def receipt_key(key: bytes | str | None = None) -> bytes:
    """Resolve and check a receipt key: `key`, else READBACK_RECEIPT_KEY. Fails closed."""
    if key is None:
        key = os.environ.get(RECEIPT_KEY_ENV)
    if not key:
        raise ReceiptKeyError(f"a receipt key is required: pass key= or set {RECEIPT_KEY_ENV}")
    raw = key.encode() if isinstance(key, str) else bytes(key)
    if len(raw) < MIN_KEY_BYTES:
        raise ReceiptKeyError(f"the receipt key must be at least {MIN_KEY_BYTES} bytes")
    with KEY_REGISTRY_LOCK:  # check and register as one step, so a concurrent alert or log cannot slip in between
        if is_log_key(raw):
            raise ReceiptKeyError(f"the receipt key must differ from {LOG_KEY_ENV}: receipts leave the machine, the log key must not")
        if is_alert_key(raw):
            raise ReceiptKeyError(f"the receipt key must differ from {ALERT_KEY_ENV}")
        note_receipt_key(raw)  # so a WebhookAlert or EvidenceLog made later in this process refuses it
    return raw


def _crypto() -> Any:
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError:
        raise ImportError("Ed25519 receipts need the cryptography package: pip install 'agent-readback[signatures]'") from None
    return ed25519


def load_signing_key(path: str | Path, password: bytes | None = None) -> Any:
    """An Ed25519 private key from a PEM file that only its owner can read (POSIX)."""
    ed25519 = _crypto()
    from cryptography.hazmat.primitives import serialization

    path = Path(path)
    if os.name == "posix" and path.stat().st_mode & 0o077:
        raise ReceiptKeyError(f"{path} must be readable by its owner only (chmod 600)")
    key = serialization.load_pem_private_key(path.read_bytes(), password=password)
    if not isinstance(key, ed25519.Ed25519PrivateKey):
        raise ReceiptKeyError(f"{path} is not an Ed25519 private key")
    return key


def load_public_key(path: str | Path) -> Any:
    """An Ed25519 public key from a PEM file."""
    ed25519 = _crypto()
    from cryptography.hazmat.primitives import serialization

    key = serialization.load_pem_public_key(Path(path).read_bytes())
    if not isinstance(key, ed25519.Ed25519PublicKey):
        raise ReceiptKeyError(f"{path} is not an Ed25519 public key")
    return key


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str).encode()


def keyed_digest(key: bytes, label: str, value: Any) -> str:
    """HMAC-SHA256 of a labelled canonical value. The label keeps digests of different roles apart."""
    return hmac.new(key, label.encode() + b":" + canonical(value), hashlib.sha256).hexdigest()


def outcome_ref(key: bytes, outcome_id: str) -> str:
    """A keyed stand-in for an outcome id, so a receipt never carries the vendor's own reference."""
    return "oid_" + keyed_digest(key, "outcome", outcome_id)[:32]


def _subject(action: str, expected: dict[str, Any], subject_fields: Iterable[str] | None) -> dict[str, Any] | None:
    names = tuple(subject_fields) if subject_fields is not None else SUBJECT_FIELDS.get(action, ())
    subject = {name: expected[name] for name in names if name in expected}
    return subject or None


def effect_of(verdict: Verdict) -> str | None:
    """Name of the real-world effect a verified verdict matched, e.g. "stripe:refund:re_1"; None otherwise."""
    if verdict.status is not Status.VERIFIED or not isinstance(verdict.observed, dict):
        return None
    system, resource, verb = (verdict.claim.action.split(".") + ["", "", ""])[:3]
    current = verdict.observed.get("current")
    if isinstance(current, dict) and current.get("id"):
        return f"{system}:{resource}:{current['id']}:{verb}"
    created = verdict.observed.get("created")
    if isinstance(created, list) and len(created) == 1 and isinstance(created[0], dict) and created[0].get("id"):
        return f"{system}:{resource}:{created[0]['id']}"
    return None


@dataclass(frozen=True)
class Receipt:
    receipt_id: str
    outcome_id: str | None
    action: str
    system: str
    query: str
    verdict: str
    billable: bool
    reasons: tuple[dict[str, Any], ...]
    checked_at: str
    issued_at: str
    claim_digest: str
    subject_digest: str | None
    observed_digest: str | None
    effect_digest: str | None
    key_id: str
    receipt_version: int = RECEIPT_VERSION
    mac_alg: str = MAC_ALG
    mac: str = field(default="", compare=False)

    def unsigned(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("mac")
        data["reasons"] = [dict(reason) for reason in self.reasons]
        return data

    def to_dict(self) -> dict[str, Any]:
        return {**self.unsigned(), "mac": self.mac}


def _mac(key: bytes, unsigned: dict[str, Any]) -> str:
    return hmac.new(key, _MAC_DOMAIN + canonical(unsigned), hashlib.sha256).hexdigest()


def _sign(signing_key: Any, unsigned: dict[str, Any]) -> str:
    return signing_key.sign(_MAC_DOMAIN + canonical(unsigned)).hex()


def _signature_ok(public_key: Any, unsigned: dict[str, Any], signature: str) -> bool:
    from cryptography.exceptions import InvalidSignature

    try:
        public_key.verify(bytes.fromhex(signature), _MAC_DOMAIN + canonical(unsigned))
    except InvalidSignature:
        return False
    return True


def _place_message(seq: int, prev_link: str, body: dict[str, Any]) -> bytes:
    # The body's digest, its position and the place before it: moving, swapping
    # or dropping a record breaks the signature on it or on the one after.
    return _PLACE_DOMAIN + canonical({"seq": seq, "prev": prev_link, "body": hashlib.sha256(canonical(body)).hexdigest()})


def _place(signing_key: Any, seq: int, prev_link: str, body: dict[str, Any]) -> dict[str, Any]:
    message = _place_message(seq, prev_link, body)
    return {"format": LOG_FORMAT, "link": hashlib.sha256(message).hexdigest(), "sig": signing_key.sign(message).hex()}


def check_places(records: list[dict[str, Any]], public_key: Any, *, allow_v1: bool = False) -> tuple[list[str], str]:
    """Check each record's signed place in the log. Returns (problems, newest place link).

    Format 1 records (no `place`) are problems unless `allow_v1`; a format 1
    record after a format 2 one is always a problem, since stripping the
    signature must not pass for an older log.
    """
    from cryptography.exceptions import InvalidSignature

    problems: list[str] = []
    prev, signed = PLACE_GENESIS, False
    for number, record in enumerate(records):
        place = record.get("place") if isinstance(record, dict) else None
        if place is None:
            if signed:
                problems.append(f"record {number}: its place in the log is not signed, after records whose place is")
            elif not allow_v1:
                problems.append(f"record {number}: log format 1, its place in the log is not signed (allow older receipts with --allow-v1)")
            continue
        signed = True
        body = record.get("body")
        if (not isinstance(place, dict) or place.get("format") != LOG_FORMAT or not isinstance(body, dict)
                or not isinstance(place.get("link"), str) or not _HEX64.fullmatch(place["link"])
                or not isinstance(place.get("sig"), str) or not _HEX128.fullmatch(place["sig"])):
            problems.append(f"record {number}: unreadable place signature")
            continue
        message = _place_message(number, prev, body)
        try:
            if not hmac.compare_digest(hashlib.sha256(message).hexdigest(), place["link"]):
                raise InvalidSignature()
            public_key.verify(bytes.fromhex(place["sig"]), message)
        except InvalidSignature:
            problems.append(f"record {number}: its place in the log does not verify: moved, swapped, or a record before it was dropped")
        prev = place["link"]
    return problems, prev


def issue_receipt(
    verdict: Verdict,
    key: bytes | str | None = None,
    *,
    outcome_id: str | None = None,
    effect: str | None = None,
    override: ReceiptVerdict | None = None,
    extra_reasons: Iterable[str] = (),
    subject_fields: Iterable[str] | None = None,
    signing_key: Any = None,
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> Receipt:
    """Turn a Readback verdict into a signed receipt.

    `effect` names the matched real-world effect (defaults to `effect_of(verdict)`);
    only its keyed digest is stored. `override` and `extra_reasons` let
    reconciliation mark an effect that already backs another outcome.
    With `signing_key` (Ed25519) the receipt is signed instead of MACed, so it
    verifies with the public key alone.
    """
    secret = receipt_key(key)
    claim = verdict.claim
    if not _ACTION.fullmatch(claim.action):
        raise ValueError(f"unsafe action name: {claim.action!r}")
    if outcome_id is not None and not _OUTCOME_ID.fullmatch(outcome_id):
        raise ValueError("outcome_id must be 1-128 of A-Z a-z 0-9 . _ : - and start with a letter or digit")
    status = override or ReceiptVerdict.from_verdict(verdict)
    if status is ReceiptVerdict.VERIFIED and verdict.status is not Status.VERIFIED:
        raise ValueError("a receipt can only be verified when the read-back verified it")
    reasons = [{"kind": finding.kind.value, "field": finding.field} for finding in verdict.findings]
    reasons += [{"kind": kind, "field": None} for kind in extra_reasons]
    if status is ReceiptVerdict.VERIFIED:
        unsettled = _unsettled(verdict)
        if unsettled is not None:
            status = unsettled
            reasons.append({"kind": "not_settled", "field": "status"})
    if effect is None:
        effect = effect_of(verdict)
    subject = _subject(claim.action, claim.expected, subject_fields)
    receipt = Receipt(
        receipt_id="rcpt_" + secrets.token_hex(16),
        outcome_id=outcome_id,
        action=claim.action,
        system=claim.action.split(".", 1)[0],
        query=QUERIES.get(claim.action, "verifier read-back"),
        verdict=status.value,
        billable=status is ReceiptVerdict.VERIFIED,
        reasons=tuple(reasons),
        checked_at=verdict.checked_at,
        issued_at=now().isoformat(),
        claim_digest=keyed_digest(secret, "claim", {"action": claim.action, "expected": claim.expected}),
        subject_digest=keyed_digest(secret, "subject", subject) if subject else None,
        observed_digest=keyed_digest(secret, "observed", verdict.observed) if verdict.observed is not None else None,
        effect_digest=effect_digest(secret, effect) if effect else None,
        key_id=receipt_key_id(secret),
        mac_alg=SIG_ALG if signing_key is not None else MAC_ALG,
    )
    if signing_key is not None:
        _crypto()
        return Receipt(**{**receipt.__dict__, "mac": _sign(signing_key, receipt.unsigned())})
    return Receipt(**{**receipt.__dict__, "mac": _mac(secret, receipt.unsigned())})


def effect_digest(key: bytes, effect: str) -> str:
    return keyed_digest(key, "effect", effect)


def receipt_key_id(key: bytes) -> str:
    """Names the receipt key a receipt's digests were made with, without revealing it.

    A signed receipt verifies with the public key alone, so this is what ties it
    to one receipt key: a log refuses receipts whose digests came from another key.
    """
    return keyed_digest(key, "key-id", "readback-receipt-key")


_FIELDS = {
    "receipt_version": int, "receipt_id": str, "outcome_id": (str, type(None)), "action": str, "system": str,
    "query": str, "verdict": str, "billable": bool, "reasons": list, "checked_at": str, "issued_at": str,
    "claim_digest": str, "subject_digest": (str, type(None)), "observed_digest": (str, type(None)),
    "effect_digest": (str, type(None)), "key_id": str, "mac_alg": str, "mac": str,
}


def verify_receipt(receipt: dict[str, Any], key: bytes | str | None = None, *, public_key: Any = None) -> str | None:
    """None if `receipt` is intact and was made with `key`; otherwise what is wrong.

    With `public_key`, an Ed25519-signed receipt is checked against it and no
    receipt key is needed; an HMAC receipt is then refused, because a public
    verifier must not accept what anyone holding the shared key could make.
    Checks the layout first, so a malformed receipt is reported, not crashed on.
    """
    secret = receipt_key(key) if public_key is None else None
    if not isinstance(receipt, dict):
        return "not a receipt object"
    if set(receipt) != set(_FIELDS):
        return "unexpected or missing fields"
    for name, kind in _FIELDS.items():
        # bool is an int subclass: `True` must not pass as version 1, and 1 must not pass as a bool
        if not isinstance(receipt[name], kind) or (kind is int and isinstance(receipt[name], bool)):
            return f"{name} has the wrong type"
    if receipt["receipt_version"] != RECEIPT_VERSION:
        return f"unsupported receipt_version {receipt['receipt_version']!r}"
    if receipt["mac_alg"] not in (MAC_ALG, SIG_ALG):
        return f"unsupported mac_alg {receipt['mac_alg']!r}"
    if public_key is not None and receipt["mac_alg"] != SIG_ALG:
        return "not signed with Ed25519: a public key cannot check it"
    if public_key is None and receipt["mac_alg"] == SIG_ALG:
        return "signed with Ed25519: check it with the issuer's public key"
    if not _RECEIPT_ID.fullmatch(receipt["receipt_id"]) or not _ACTION.fullmatch(receipt["action"]):
        return "bad receipt_id or action"
    if receipt["verdict"] not in {v.value for v in ReceiptVerdict}:
        return "unknown verdict"
    if receipt["billable"] is not (receipt["verdict"] == ReceiptVerdict.VERIFIED.value):
        return "billable does not match the verdict"
    if receipt["outcome_id"] is not None and not _OUTCOME_ID.fullmatch(receipt["outcome_id"]):
        return "bad outcome_id"
    for name in ("claim_digest", "subject_digest", "observed_digest", "effect_digest", "key_id"):
        if receipt[name] is not None and not _HEX64.fullmatch(receipt[name]):
            return f"{name} must be 64 lowercase hex characters"
    unsigned = {k: v for k, v in receipt.items() if k != "mac"}
    if receipt["mac_alg"] == SIG_ALG:
        if not _HEX128.fullmatch(receipt["mac"]):
            return "mac must be a 128-character hex Ed25519 signature"
        if not _signature_ok(public_key, unsigned, receipt["mac"]):
            return "the signature does not match: the receipt was edited or signed by another key"
        return None
    if not _HEX64.fullmatch(receipt["mac"]):
        return "mac must be 64 lowercase hex characters"
    if not hmac.compare_digest(receipt["mac"], _mac(secret, unsigned)):
        return "the MAC does not match: the receipt was edited or made with another key"
    if not hmac.compare_digest(receipt["key_id"], receipt_key_id(secret)):
        return "key_id does not name the key the receipt was made with"
    return None


def _same_public_key(a: Any, b: Any) -> bool:
    from cryptography.hazmat.primitives import serialization

    raw = serialization.Encoding.Raw, serialization.PublicFormat.Raw
    return hmac.compare_digest(a.public_bytes(*raw), b.public_bytes(*raw))


class AlreadyBilled(ValueError):
    """Raised by `ReceiptLog.append` for a verified receipt whose effect that log already billed."""


class ReceiptLog(EvidenceLog):
    """Append-only, hash-chained file of receipts, keyed with the receipt key.

    Same file guarantees as EvidenceLog (owner-only, append mode, optional
    anchor). It refuses to open a file that holds anything but receipts, so
    receipts never land in an evidence log.

    `require_signed=True` (with `public_key=`) refuses every receipt that is
    not Ed25519-signed, so a log made with only the shared HMAC key cannot
    pass a check against the issuer's public key. With a signing key every
    record also gets a signed `place` (log format 2); `allow_v1=True` accepts
    older records without one when `require_signed` is set.

    An effect is billed at most once per log: appending a second verified
    receipt for an effect the log already holds as verified raises
    `AlreadyBilled`, checked under the same lock as the write, so overlapping
    `reconcile()` calls that share one `ReceiptLog` cannot both bill it. The
    check covers writers in this process that share the instance; give each
    receipt log a single writing process.
    """

    _is_evidence_log = False

    @staticmethod
    def _resolve_key(key: bytes | str | None) -> bytes:
        return receipt_key(key)

    def __init__(self, path: str | Path, key: bytes | str | None = None, anchor: Any = None, *,
                 signing_key: Any = None, public_key: Any = None, require_signed: bool = False,
                 allow_v1: bool = False) -> None:
        if Path(path).is_symlink():
            raise ValueError(f"{path} is a symbolic link; give the receipt log's real path")
        super().__init__(path, key=key, anchor=anchor)
        if signing_key is not None and public_key is not None and not _same_public_key(signing_key.public_key(), public_key):
            # Each place would be signed with one key and checked with the other, so the log could never verify.
            raise ValueError("public_key is not the public key of signing_key")
        self.signing_key = signing_key
        self.public_key = public_key if public_key is not None or signing_key is None else signing_key.public_key()
        if require_signed and self.public_key is None:
            raise ValueError("require_signed needs public_key= or signing_key=")
        self.require_signed = require_signed
        self.allow_v1 = allow_v1
        self._contents_checked = False
        self._place_link, self._placed = PLACE_GENESIS, False
        self._billed: set[str] = set()  # verified effect digests, loaded with the first content check
        for number, record in enumerate(self.records()):
            if record["body"].get("receipt_version") is None:
                raise ValueError(f"{self.path} is not a receipt log (record {number} is not a receipt)")
            if isinstance(record.get("place"), dict) and isinstance(record["place"].get("link"), str):
                self._place_link, self._placed = record["place"]["link"], True

    @staticmethod
    def public_head_of(path: str | Path) -> str | None:
        """Newest signed place link in a receipt log, read without any key. None for a format 1 log."""
        head = None
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                try:
                    place = json.loads(line).get("place")
                except (ValueError, AttributeError):
                    continue
                if isinstance(place, dict) and isinstance(place.get("link"), str):
                    head = place["link"]
        return head

    @property
    def place_head(self) -> str | None:
        """Newest signed place link (log format 2). Publish it with the count so a buyer can catch dropped receipts."""
        return self._place_link if self._placed else None

    def _record_extras(self, seq: int, body: dict[str, Any]) -> dict[str, Any]:
        return {} if self.signing_key is None else {"place": _place(self.signing_key, seq, self._place_link, body)}

    def _wrote(self, record: dict[str, Any]) -> None:
        # Runs once the record is on disk and before the anchor is told, so an
        # anchor failure raised as an error cannot leave a billed effect untracked.
        if "place" in record:
            self._place_link, self._placed = record["place"]["link"], True
        body = record["body"]
        if self._contents_checked and body.get("verdict") == ReceiptVerdict.VERIFIED.value and body.get("effect_digest"):
            self._billed.add(body["effect_digest"])

    def append(self, receipt: Receipt) -> str:  # type: ignore[override]
        if not isinstance(receipt, Receipt):
            raise TypeError("ReceiptLog.append takes a Receipt")
        problem = self._check(receipt.to_dict())
        if problem:
            raise ValueError(f"refusing to log a receipt that does not verify with this log's key: {problem}")
        with self._lock:
            if self._placed and self.signing_key is None:
                raise ValueError(f"{self.path.name} signs each receipt's place in the log: open it with signing_key=")
            if not self._contents_checked:
                # Opened with another key, or tampered with: appending would
                # extend a chain that no single key can verify.
                problems = self.verify()
                if problems:
                    raise ValueError(f"refusing to append to {self.path.name}: it does not verify with this log's keys: {problems[0]}")
                self._billed = {r["effect_digest"] for r in self.receipts()
                                if r["verdict"] == ReceiptVerdict.VERIFIED.value and r["effect_digest"]}
                self._contents_checked = True
            digest = receipt.effect_digest if receipt.billable else None
            if digest and digest in self._billed:
                raise AlreadyBilled(f"{self.path.name} already holds a verified receipt for this effect")
            return self._write(receipt.to_dict())  # _wrote() records the billed effect

    def _check(self, body: dict[str, Any]) -> str | None:
        if isinstance(body, dict) and body.get("mac_alg") == SIG_ALG:
            if self.public_key is None:
                return "signed with Ed25519: open the log with public_key= or signing_key="
            problem = verify_receipt(body, public_key=self.public_key)
            if problem is None and not hmac.compare_digest(body["key_id"], receipt_key_id(self.key)):
                # Its digests came from another receipt key, so its effect would not match what this log billed.
                return "made with another receipt key: its digests do not match this log's"
            return problem
        if self.require_signed:
            # Checking against the issuer's public key: a receipt that only the
            # shared HMAC key vouches for does not prove who issued it.
            return "not signed with Ed25519: the issuer's public key cannot vouch for it"
        return verify_receipt(body, self.key)

    def receipts(self) -> list[dict[str, Any]]:
        return [record["body"] for record in self.records()]

    def verify(self) -> list[str]:
        """Every problem found: a broken chain and each receipt that does not verify. Empty when intact."""
        problems: list[str] = []
        intact, bad = self.verify_chain()
        if not intact:
            problems.append(f"chain broken at record {bad} (line {bad + 1})")
        records = self.records()
        for number, record in enumerate(records):
            problem = self._check(record["body"])
            if problem:
                problems.append(f"record {number}: {problem}")
        if self.public_key is not None:
            # Format 1 records are fine where the keyed chain is the check, unless only signatures may vouch.
            place_problems, _ = check_places(records, self.public_key, allow_v1=self.allow_v1 or not self.require_signed)
            problems += place_problems
        return problems


def verify_signed_receipts(path: str | Path, public_key: Any, *, allow_v1: bool = False,
                           head: str | None = None) -> tuple[int, list[str]]:
    """Check a receipt log you did not write, with the issuer's Ed25519 public key only.

    Proves each receipt came from the issuer and was not edited, and, for log
    format 2, that each sits where the issuer wrote it: a swapped, moved or
    dropped receipt fails. Dropped newest receipts need `head`, the place link
    the issuer published (`ReceiptLog.place_head`). Format 1 records, whose
    place is not signed, fail unless `allow_v1`; for those only the receipt
    key (verify-receipts with --anchor or --head) catches swaps and drops.
    Returns (number of receipts, problems).
    """
    problems: list[str] = []
    previous: object = "0" * 64
    records: list[dict[str, Any]] = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle):
            try:
                record = json.loads(line)
            except ValueError:
                problems.append(f"record {number}: not JSON")
                records.append({})
                continue
            records.append(record if isinstance(record, dict) else {})
            if not isinstance(record, dict) or record.get("seq") != number or record.get("prev") != previous:
                problems.append(f"record {number}: out of order or not linked to the record before")
            body = record.get("body") if isinstance(record, dict) else None
            problem = verify_receipt(body, public_key=public_key) if isinstance(body, dict) else "no receipt body"
            if problem:
                problems.append(f"record {number}: {problem}")
            link = record.get("hash") if isinstance(record, dict) else None
            if isinstance(link, str) and _HEX64.fullmatch(link):
                previous = link
            else:  # a missing or malformed hash links to nothing, so no record can follow it
                problems.append(f"record {number}: missing or malformed hash")
                previous = _NO_LINK
    place_problems, _ = check_places(records, public_key, allow_v1=allow_v1)
    problems += place_problems
    if head is not None:
        wanted = head.strip().lower()
        links = [r.get("place", {}).get("link") if isinstance(r.get("place"), dict) else None for r in records]
        if wanted not in links:
            problems.append("the given head is not in the log: receipts were dropped or rewritten")
    return len(records), problems
