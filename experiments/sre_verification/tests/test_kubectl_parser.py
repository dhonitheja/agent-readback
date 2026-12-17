import unittest
from claims import Claim, Verdict
from text_verifier import verify_text

class TextTests(unittest.TestCase):
    def setUp(self):
        self.doc = {"kubectl get pods -n demo": "NAME READY STATUS RESTARTS AGE\napi 0/1 CrashLoopBackOff 4 (5s ago) 1m",
                    "kubectl describe pods api -n demo": "Name: api\nNamespace: demo\nStatus: Running\nContainers:\n  app:\n    State: Waiting\n      Reason: CrashLoopBackOff\n    Last State: Terminated\n      Reason: OOMKilled\n    Restart Count: 4\nEvents:\n  Warning Failed"}
    def check(self, predicate, value, container=None):
        return verify_text(Claim("demo", "Pod", "api", predicate, value, container=container), self.doc)
    def test_display(self):
        self.assertEqual(self.check("display_status", "CrashLoopBackOff")["verdict"], Verdict.VERIFIED)
    def test_phase_distinct(self):
        self.assertEqual(self.check("phase", "Running")["verdict"], Verdict.VERIFIED)
    def test_reason(self):
        self.assertEqual(self.check("last_termination_reason", "OOMKilled", "app")["verdict"], Verdict.VERIFIED)
    def test_restart(self):
        self.assertEqual(self.check("restart_count", 0, "app")["verdict"], Verdict.CONTRADICTED)
    def test_no_container_guess(self):
        self.assertEqual(self.check("restart_count", 4)["verdict"], Verdict.INSUFFICIENT_TELEMETRY)
    def test_conflict(self):
        self.doc["kubectl get pods -n demo -o wide"] = "NAME READY STATUS RESTARTS AGE\napi 1/1 Running 4 1m"
        self.assertEqual(self.check("display_status", "Running")["verdict"], Verdict.INSUFFICIENT_TELEMETRY)
    def test_evidence(self):
        self.assertEqual(self.check("pod_restart_count", 4)["evidence"][0]["line"], 2)
