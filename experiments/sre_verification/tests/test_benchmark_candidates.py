import unittest
from benchmark_candidates import candidates
class CandidateTests(unittest.TestCase):
    def test_candidates(self):
        rows=candidates("dev1",{"observations":[{"entity":"entity_1","predicate":"pod_restart_count","value":0}]},{"entity_1":("n","p",None)})
        self.assertEqual(len(rows),2)
        self.assertEqual({r["claim"]["expected"] for r in rows},{0,1})
        self.assertTrue(all(set(r)=={"incident","claim_id","claim"} for r in rows))
    def test_limit(self):
        self.assertEqual(len(candidates("dev1",{"observations":[{"entity":"entity_1","predicate":"pod_restart_count","value":0}]},{"entity_1":("n","p",None)},1)),1)
