import unittest
from claims import Claim,Verdict
from text_ownership import parse_owners,verify_name_ownership

class TextOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.doc={"kubectl describe pod p -n demo":"Name: p\nNamespace: demo\nControlled By: ReplicaSet/r",
                  "kubectl describe rs r -n demo":"Name: r\nNamespace: demo\nControlled By: Deployment/d"}
    def verdict(self,name="d"):
        return verify_name_ownership(Claim("demo","Deployment",name,"owns_pod_by_name","p"),parse_owners(self.doc))["verdict"]
    def test_correct(self):
        self.assertEqual(self.verdict(),Verdict.VERIFIED)
    def test_incorrect(self):
        self.assertEqual(self.verdict("other"),Verdict.CONTRADICTED)
    def test_conflict(self):
        self.doc["kubectl describe pods p -n demo"]="Name: p\nNamespace: demo\nControlled By: ReplicaSet/other"
        self.assertEqual(self.verdict(),Verdict.INSUFFICIENT_TELEMETRY)
    def test_missing(self):
        del self.doc["kubectl describe rs r -n demo"]
        self.assertEqual(self.verdict(),Verdict.INSUFFICIENT_TELEMETRY)
    def test_namespace(self):
        self.doc["kubectl describe rs r -n demo"]="Name: r\nNamespace: other\nControlled By: Deployment/d"
        self.assertEqual(self.verdict(),Verdict.INSUFFICIENT_TELEMETRY)
