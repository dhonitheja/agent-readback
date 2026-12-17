import unittest
from benchmark_score import score
class BenchmarkTests(unittest.TestCase):
    def fixture(self):
        labels=["VERIFIED","CONTRADICTED","UNSUPPORTED"]
        p=[{"incident":"i"+str(i),"claim_id":"c","verdict":v} for i,v in enumerate(labels)]
        return [dict(r,evidence_note="Independent annotation fixture") for r in p],p
    def test_perfect(self):
        g,p=self.fixture()
        r=score(g,p,p,20)
        self.assertEqual(r["verifier"]["macro_f1"],1)
        self.assertEqual(r["macro_f1_delta"],0)
    def test_abstention(self):
        g,p=self.fixture()
        q=[dict(r,verdict="INSUFFICIENT_TELEMETRY") for r in p]
        r=score(g,q,p,20)
        self.assertEqual(r["verifier"]["macro_f1"],0)
        self.assertEqual(r["verifier"]["abstention_rate"],1)
    def test_missing(self):
        g,p=self.fixture()
        with self.assertRaises(ValueError): score(g,p[:-1],p,1)
    def test_false_verified(self):
        g,p=self.fixture()
        q=[dict(r,verdict="VERIFIED") for r in p]
        self.assertEqual(score(g,q,p,20)["verifier"]["false_verified_rate"],1)
