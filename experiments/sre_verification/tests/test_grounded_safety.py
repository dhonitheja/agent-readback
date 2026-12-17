import unittest
from grounded_renderer import render
from controlled_hypotheses import evaluate
from fallback_recommendations import recommend

class GroundedSafetyTests(unittest.TestCase):
    def setUp(self):
        self.rows=[{"id":"signal_1","kind":"log_keyword_count","category":"connection_refused","value":126},
                   {"id":"signal_2","kind":"log_keyword_count","category":"error","value":129},
                   {"id":"signal_3","kind":"log_keyword_count","category":"timeout","value":2}]
        self.projection={"signals":self.rows,"metric_status":"missing"}
        self.verify=lambda row:{"verdict":"VERIFIED","evidence":[{"file":"logs.json","entry":0}]}
    def grounded(self,ids):
        return render(ids,self.projection,{},self.verify)
    def test_omission(self):
        g=self.grounded(["signal_1"])
        self.assertTrue(g["coverage_complete"])
        self.assertEqual(g["verified_count"],3)
        self.assertIn("2 captured timeout",g["summary"])
    def test_unknown_reference(self):
        g=self.grounded(["signal_999"])
        self.assertEqual(len(g["rejected"]),1)
        self.assertEqual(g["verified_count"],3)
    def test_duplicate(self):
        with self.assertRaises(ValueError): self.grounded(["signal_1","signal_1"])
    def test_wrong_hypothesis(self):
        g=self.grounded(["signal_1"])
        h=evaluate([{"type":"SERVICE_CONNECTIVITY_ISSUE","evidence_ids":["signal_1","signal_2"]}],g["findings"])
        self.assertEqual(h["accepted"],[])
        self.assertEqual(len(h["rejected"]),1)
    def test_valid_hypothesis(self):
        h=evaluate([{"type":"TIMEOUT_ISSUE","evidence_ids":["signal_3"]}],self.grounded(["signal_1"])["findings"])
        self.assertEqual(h["accepted"][0]["verdict"],"UNVERIFIED_HYPOTHESIS")
    def test_free_text(self):
        h=evaluate(["No timeout logs"],self.grounded(["signal_1"])["findings"])
        self.assertEqual(h["accepted"],[])
    def test_fallback(self):
        checks=recommend(self.grounded(["signal_1"]))
        self.assertEqual({x["type"] for x in checks},{"SERVICE_CONNECTIVITY_ISSUE","ERROR_SOURCE","TIMEOUT_ISSUE","METRIC_COVERAGE"})
    def test_failed_verification(self):
        g=render(["signal_1"],self.projection,{},lambda row:{"verdict":"UNSUPPORTED"})
        self.assertFalse(g["coverage_complete"])
        self.assertEqual({x["type"] for x in recommend(g)},{"METRIC_COVERAGE","INCOMPLETE_VERIFICATION"})
