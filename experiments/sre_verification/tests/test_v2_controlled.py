import unittest
from claims import Claim, Verdict
from text_verifier import verify_text

class V2ControlledTests(unittest.TestCase):
    def setUp(self):
        self.doc = {
            "kubectl get pods -n demo": "NAME READY STATUS RESTARTS AGE\napi 0/1 CrashLoopBackOff 4 1m",
            "kubectl describe pods api -n demo": "Name: api\nNamespace: demo\nStatus: Running\nContainers:\n  app:\n    State: Waiting\n      Reason: CrashLoopBackOff\n    Last State: Terminated\n      Reason: OOMKilled\n    Restart Count: 4\nEvents:\n"
        }

    def check(self, expected_verdict, predicate, expected, **kwargs):
        fields = dict(namespace="demo", kind="Pod", name="api",
                      predicate=predicate, expected=expected)
        fields.update(kwargs)
        self.assertEqual(verify_text(Claim(**fields), self.doc)["verdict"], expected_verdict)

    def test_conflicting_capture_both_directions(self):
        self.doc["kubectl get pods -n demo -o wide"] = "NAME READY STATUS RESTARTS AGE\napi 1/1 Running 4 1m"
        for value in ("Running", "CrashLoopBackOff"):
            self.check(Verdict.INSUFFICIENT_TELEMETRY, "display_status", value)

    def test_container_identity(self):
        self.check(Verdict.VERIFIED, "restart_count", 4, container="app")
        self.check(Verdict.INSUFFICIENT_TELEMETRY, "restart_count", 4, container="other")

    def test_namespace_identity(self):
        self.check(Verdict.INSUFFICIENT_TELEMETRY, "display_status", "CrashLoopBackOff", namespace="other")

    def test_missing_pod(self):
        self.check(Verdict.INSUFFICIENT_TELEMETRY, "display_status", "Running", name="missing")

    def test_historical_claim(self):
        self.check(Verdict.INSUFFICIENT_TELEMETRY, "display_status", "CrashLoopBackOff", time_scope="before_capture")

    def test_unconfirmed_uid(self):
        self.check(Verdict.INSUFFICIENT_TELEMETRY, "display_status", "CrashLoopBackOff", uid="unknown")

    def test_causality_not_inferred(self):
        self.check(Verdict.UNSUPPORTED, "root_cause", "network failure")

    def test_container_contradiction(self):
        self.check(Verdict.CONTRADICTED, "restart_count", 0, container="app")
