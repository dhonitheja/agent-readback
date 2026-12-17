import unittest
from claims import Claim
from benchmark_judge import request_for,run
class JudgeTests(unittest.TestCase):
    def test_alias(self):
        raw=request_for(Claim("private","Pod","secret-name","pod_restart_count",0),{"observations":[{"entity":"entity_1","predicate":"pod_restart_count","value":0}]},{"entity_1":("private","secret-name",None)})
        self.assertIsNotNone(raw)
        self.assertNotIn(b"secret-name",raw)
        self.assertNotIn(b"private",raw)
    def test_unsupported(self):
        self.assertIsNone(request_for(Claim("n","Pod","p","root_cause","secret"),{},{}))
    def test_outage(self):
        def fail(raw): raise TimeoutError()
        p,u=run([{"incident":"dev1","claim_id":"c"}],[b"request"],fail)
        self.assertEqual(p[0]["verdict"],"INSUFFICIENT_TELEMETRY")
        self.assertEqual(u[0]["status"],"inference_failed")
    def test_no_request(self):
        p,u=run([{"incident":"dev1","claim_id":"c"}],[None],lambda _:self.fail("Unexpected call"))
        self.assertEqual(u[0]["status"],"outside_projection")
