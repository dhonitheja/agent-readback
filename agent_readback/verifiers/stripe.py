"""Read-back verifier for Stripe refunds.

Action:
  stripe.refund.create   expected: payment_intent (required), amount (integer,
                         smallest currency unit), currency, and optionally status

It lists refunds for the payment intent before and after the action. A refund
that was claimed but is absent is `missing`; a wrong amount or currency is
`wrong_value`; a second new refund is `extra_effect` (a double refund). A refund
that matches but is still `pending` with the bank, or waits on the customer
(`requires_action`), is `unverified` with a `pending` finding; pass that verdict
to `agent_readback.recheck` once the bank has had time to settle it. Unless the
claim names a status, only a `succeeded` refund verifies: `failed` and
`canceled` are `failed`, and a status Readback does not know is `unverified`.

Build the client with a restricted, read-only Stripe key, for example:
    httpx.Client(base_url="https://api.stripe.com", auth=(RESTRICTED_KEY, ""))
"""

from __future__ import annotations

import base64
from typing import Any

import httpx

from ..core import Claim, Finding, FindingKind, Status, Verdict, compare_fields

CREATE = "stripe.refund.create"
FIELDS = ("id", "amount", "currency", "status", "payment_intent", "charge")
UNSETTLED = ("pending", "requires_action")  # may still succeed; re-check later
REFUSED = ("failed", "canceled")
MAX_PAGES = 50  # 5000 refunds on one payment intent; a server that pages forever gets `unverified`, not a hang


def _api_key(client: httpx.Client) -> str | None:
    """The static key the client sends (Basic auth user or Bearer token), or None if unknown.

    Only httpx's own BasicAuth is run: it just sets a header. Any other auth flow
    could make network calls or need an async client, so it is never invoked here
    and its key counts as unknown.
    """
    request = client.build_request("GET", "/v1/refunds")
    if type(client.auth) is httpx.BasicAuth:  # exactly; a subclass may override the flow. e.g. auth=(key, "")
        request = next(client.auth.sync_auth_flow(request))
    scheme, _, value = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() == "basic":
        try:
            value = base64.b64decode(value).decode().partition(":")[0]
        except ValueError:
            return None
    return value.strip() or None


class StripeRefundVerifier:
    def __init__(self, client: httpx.Client) -> None:
        # ponytail: prefix check on static keys only. It stops a secret key (which can
        # also create refunds) passed as Basic auth or a Bearer header, but cannot prove
        # an rk_ key is read-only (examples/stripe_sandbox.py checks that live) and does
        # not see keys from custom auth flows or added per request.
        key = _api_key(client)
        if key is not None and key.startswith("sk_"):
            raise ValueError(
                "StripeRefundVerifier needs a restricted read-only key (rk_...), not a secret key "
                "(sk_...): a secret key can also create refunds, which defeats the independent check"
            )
        self.client = client

    def _refunds(self, payment_intent: str) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        params: dict[str, Any] = {"payment_intent": payment_intent, "limit": 100}
        cursors: set[str] = set()
        for _ in range(MAX_PAGES):
            response = self.client.get("/v1/refunds", params=params)
            response.raise_for_status()
            # Server JSON is untrusted: a wrong shape is a read error (unverified), never a crash.
            page = response.json()
            if not isinstance(page, dict):
                raise ValueError("malformed Stripe response: refund page is not an object")
            # No default for data or has_more: an error body or {} must not read as "no refunds" (a false FAILED).
            items, has_more = page.get("data"), page.get("has_more")
            if not isinstance(items, list) or not isinstance(has_more, bool):
                raise ValueError("malformed Stripe response: data is not a list or has_more is not a boolean")
            for item in items:
                if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
                    # A blank id would become a snapshot key and let a malformed refund verify a claim.
                    raise ValueError("malformed Stripe response: refund without a string id")
                found[item["id"]] = {name: item.get(name) for name in FIELDS}
            if not has_more:
                return found
            if not items:  # more pages promised but no cursor to reach them: an incomplete read
                raise ValueError("malformed Stripe response: has_more is true but the page is empty")
            cursor = items[-1]["id"]
            if cursor in cursors:  # the server repeats a page: stop now, not after MAX_PAGES requests
                raise ValueError("Stripe refund pagination did not advance")
            cursors.add(cursor)
            params["starting_after"] = cursor
        raise ValueError(f"more than {MAX_PAGES} pages of refunds; refusing to continue")

    @staticmethod
    def _payment_intent(claim: Claim) -> str:
        payment_intent = claim.expected["payment_intent"]
        if not isinstance(payment_intent, str) or not payment_intent.strip():
            # Without it the list endpoint returns refunds for every payment on the account.
            raise ValueError("claim payment_intent is not a non-empty string")
        return payment_intent

    def snapshot(self, claim: Claim) -> set[str] | None:
        try:
            return set(self._refunds(self._payment_intent(claim)))
        except (httpx.HTTPError, KeyError, ValueError):
            return None

    def check(self, claim: Claim, before: set[str] | None) -> Verdict:
        unreachable = lambda why: Verdict(  # noqa: E731
            Status.UNVERIFIED, claim, (Finding(FindingKind.UNREACHABLE, why),)
        )
        if before is None:
            return unreachable("no snapshot was taken before the action")
        if claim.action != CREATE:
            return unreachable(f"unknown action {claim.action!r}")
        try:
            now = self._refunds(self._payment_intent(claim))
        except (httpx.HTTPError, KeyError, ValueError) as error:
            return unreachable(f"could not read Stripe: {error}")
        return self._judge(claim, before, now)

    def _judge(self, claim: Claim, before: set[str], now: dict[str, dict[str, Any]]) -> Verdict:
        created = [item for key, item in now.items() if key not in before]
        if not created:
            finding = Finding(FindingKind.MISSING, "no new refund exists for this payment")
            return Verdict(Status.FAILED, claim, (finding,), {"created": []})
        ranked = sorted(created, key=lambda item: len(compare_fields(claim.expected, item)))
        best, others = ranked[0], ranked[1:]
        findings = compare_fields(claim.expected, best)
        status = best.get("status")
        if "status" not in claim.expected and status != "succeeded" and status not in REFUSED and not findings and not others:
            if status in UNSETTLED:
                # Not yet settled by the bank or the customer: neither proven nor contradicted. Re-check later.
                pending = Finding(FindingKind.PENDING, f"refund {best['id']} is still {status}; re-check later")
            else:
                # A missing or unknown status is not proof that money moved.
                pending = Finding(FindingKind.UNREACHABLE, f"refund {best['id']} has status {status!r}, which Readback does not judge")
            return Verdict(Status.UNVERIFIED, claim, (pending,), {"created": created})
        if "status" not in claim.expected and status in REFUSED:
            findings.append(
                Finding(FindingKind.WRONG_VALUE, f"refund status is {status!r}", "status", "succeeded", status)
            )
        findings += [
            Finding(FindingKind.EXTRA_EFFECT, f"unclaimed refund {other['id']} was also created", actual=other)
            for other in others
        ]
        verdict = Status.VERIFIED if not findings else Status.FAILED
        return Verdict(verdict, claim, tuple(findings), {"created": created})

    def recheck(self, claim: Claim, observed: dict[str, Any]) -> Verdict:
        """Judge the refunds seen at the first check again; refunds created since then are not counted."""
        if claim.action != CREATE:
            return Verdict(Status.UNVERIFIED, claim, (Finding(FindingKind.UNREACHABLE, f"unknown action {claim.action!r}"),))
        try:
            first = {item["id"] for item in observed["created"]}
            now = self._refunds(self._payment_intent(claim))  # one read, so nothing slips in between
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            # Keep `observed` so the caller can queue this verdict again.
            finding = Finding(FindingKind.UNREACHABLE, f"could not re-check Stripe: {error}")
            return Verdict(Status.UNVERIFIED, claim, (finding,), observed)
        return self._judge(claim, set(now) - first, now)
