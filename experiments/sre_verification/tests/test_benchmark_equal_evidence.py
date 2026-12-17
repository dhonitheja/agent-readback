import unittest
from claims import Claim
from benchmark_judge import request_for
from benchmark_equal_evidence import rule,paired
class EqualEvidenceTests(unittest.TestCase):
    def request(self,values,expected=0):
        return request_for(Claim("n","Pod","p","pod_restart_count",expected),{"observations":[{"entity":"entity_1","predicate":"pod_restart_count","value":v} for v in values]},{"entity_1":("n","p",None)})
    def test_match(self): self.assertEqual(rule(self.request([0])),"VERIFIED")
    def test_mismatch(self): self.assertEqual(rule(self.request([1])),"CONTRADICTED")
    def test_conflict(self): self.assertEqual(rule(self.request([0,1])),"INSUFFICIENT_TELEMETRY")
    def test_missing(self): self.assertEqual(rule(None),"INSUFFICIENT_TELEMETRY")
    def test_pair(self):
        p,j,u=paired([{"incident":"dev1","claim_id":"c1"}],[self.request([0])],lambda raw:("VERIFIED",{}))
        self.assertEqual(p,j)
        self.assertEqual(u[0]["status"],"completed")
