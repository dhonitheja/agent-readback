import unittest
from unittest.mock import patch
import multi_source as m
from deterministic_workflow import compare_report
from copy import deepcopy

class RecoveryTests(unittest.TestCase):
    def run_failure(self,error):
        projection={"signals":[]}
        with patch.object(m,"verify_chain"),patch.object(m,"infer",side_effect=error):
            report,usage,failure=m.infer_or_fallback(m.build_request(projection),projection,b"",{}, {})
        self.assertEqual(report,{"evidence_ids":[],"hypotheses":[]})
        self.assertEqual(failure,type(error).__name__)
    def test_offline(self): self.run_failure(ConnectionRefusedError())
    def test_timeout(self): self.run_failure(TimeoutError())
    def test_bad_json(self): self.run_failure(ValueError("invalid JSON"))
    def test_authorization(self):
        projection={"signals":[]}
        with patch.object(m,"verify_chain",side_effect=PermissionError()),patch.object(m,"infer") as infer:
            with self.assertRaises(PermissionError):
                m.infer_or_fallback(m.build_request(projection),projection,b"",{}, {})
            infer.assert_not_called()
    def test_tampering(self):
        fresh={"grounded_report":{"findings":[{"observation":{"value":2},"evidence":[{"entry":1}]}]},"recommended_checks":[{"type":"TIMEOUT"}]}
        submitted=deepcopy(fresh)
        self.assertTrue(compare_report(fresh,submitted)["imported_findings_match"])
        submitted["grounded_report"]["findings"][0]["observation"]["value"]=99
        self.assertFalse(compare_report(fresh,submitted)["imported_findings_match"])
        submitted=deepcopy(fresh)
        submitted["grounded_report"]["findings"][0]["evidence"][0]["entry"]=9
        self.assertFalse(compare_report(fresh,submitted)["imported_findings_match"])
        submitted["recommended_checks"]=[]
        self.assertFalse(compare_report(fresh,submitted)["imported_checks_match"])
