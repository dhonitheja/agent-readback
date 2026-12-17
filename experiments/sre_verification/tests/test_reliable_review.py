import unittest
from unittest.mock import patch
from reliable_review import review

class ReliableReviewTests(unittest.TestCase):
    @patch("reliable_review.evaluate",return_value=[{"claim":{},"result":{"verdict":"VERIFIED"}}])
    def test_mixed(self,evaluate):
        rows=[None,{"entity":"fake","predicate":"phase","value":"Running"},{"entity":"e","predicate":"phase","value":"Running"}]
        out=review(None,{"claims":rows,"summary":"Unverified causal conclusion"},{"e":("ns","pod",None)})
        self.assertEqual([r["result"]["verdict"] for r in out["results"]],["INVALID_CLAIM","INVALID_CLAIM","VERIFIED"])
        self.assertEqual(out["narrative_status"],"UNCHECKED")
        self.assertIsNone(out["semantic_claim_coverage"])
        self.assertFalse(out["report_verified"])
    def test_empty(self):
        self.assertIsNone(review(None,{"claims":[]},{})["structured_validation_fraction"])
    def test_temporal_rejected(self):
        out=review(None,{"claims":[{"entity":"e","predicate":"phase","value":"Running","time_scope":"yesterday"}]},{"e":("ns","pod",None)})
        self.assertEqual(out["results"][0]["result"]["verdict"],"INVALID_CLAIM")
