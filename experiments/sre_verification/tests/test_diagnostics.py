import unittest
import json
from diagnostics import summarize

class DiagnosticTests(unittest.TestCase):
    def test_private_values_not_emitted(self):
        doc={"kubectl get pods -n private-namespace":"NAME READY STATUS RESTARTS AGE\nprivate-pod 1/1 Running 2 1m"}
        result=summarize(doc,{"private-stream":["error private-token timeout"]},{"secret":"private-alert"})
        serialized=json.dumps(result)
        self.assertNotIn("private-",serialized)
        self.assertEqual(result["signals"]["nonzero_restart_observations"],1)
        self.assertEqual(result["log_keyword_line_counts"]["timeout"],1)
        self.assertFalse(result["external_model_approved"])
    def test_missing_coverage(self):
        result=summarize({}, {}, {})
        self.assertEqual(result["coverage"]["state_observations"],0)
        self.assertFalse(result["coverage"]["metrics_file_present"])
        self.assertFalse(result["coverage"]["alert_capture_nonempty"])
    def test_name_backed_relationship(self):
        doc={"kubectl get pods -n ns":"NAME READY STATUS RESTARTS AGE\np 1/1 Running 0 1m",
             "kubectl describe pod p -n ns":"Name: p\nNamespace: ns\nControlled By: ReplicaSet/r",
             "kubectl describe rs r -n ns":"Name: r\nNamespace: ns\nControlled By: Deployment/d"}
        result=summarize(doc,{}, {})
        self.assertEqual(len(result["links"]),2)
        self.assertTrue(all(x["strength"]=="name_backed" for x in result["links"]))
