import unittest
from claims import Claim, Verdict
from telemetry import resources
from verifier import verify

class VerifierTests(unittest.TestCase):
    def setUp(self):
        self.doc = {"items": [{"kind": "Pod", "metadata": {"name": "api", "namespace": "demo"},
                    "status": {"phase": "Running", "containerStatuses": [{"name": "app", "restartCount": 5,
                    "lastState": {"terminated": {"reason": "OOMKilled"}}}]}}]}
        self.resources = resources(self.doc)

    def claim(self, predicate, expected, **kw):
        return Claim("demo", "Pod", "api", predicate, expected, **kw)

    def test_verified(self):
        result = verify(self.claim("restart_count", 5, container="app"), self.resources)
        self.assertEqual(result.verdict, Verdict.VERIFIED)
        self.assertEqual(result.evidence.pointer, "/items/0/status/containerStatuses/0/restartCount")

    def test_contradicted(self):
        self.assertEqual(verify(self.claim("last_termination_reason", "Error", container="app"), self.resources).verdict, Verdict.CONTRADICTED)

    def test_missing_container(self):
        self.assertEqual(verify(self.claim("restart_count", 0, container="other"), self.resources).verdict, Verdict.INSUFFICIENT_TELEMETRY)

    def test_ambiguous(self):
        self.assertEqual(verify(self.claim("phase", "Running"), self.resources * 2).verdict, Verdict.INSUFFICIENT_TELEMETRY)

    def test_temporal(self):
        self.assertEqual(verify(self.claim("phase", "Running", time_scope="yesterday"), self.resources).verdict, Verdict.INSUFFICIENT_TELEMETRY)

    def test_causal(self):
        self.assertEqual(verify(self.claim("root_cause", "OOM"), self.resources).verdict, Verdict.UNSUPPORTED)

    def test_future(self):
        self.assertEqual(verify(self.claim("future_prevention", "restart"), self.resources).verdict, Verdict.NOT_VERIFIABLE)
