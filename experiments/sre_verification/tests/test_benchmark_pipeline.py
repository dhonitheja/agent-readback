import unittest
from benchmark_pipeline import evaluate
class PipelineTests(unittest.TestCase):
    def inputs(self):
        rows=[{"incident":"dev1","claim_id":"c1","claim":{"namespace":"n","kind":"Pod","name":"p","predicate":"phase","expected":"Running"}}]
        pred=[{"incident":"dev1","claim_id":"c1","verdict":"VERIFIED"}]
        gold=[dict(pred[0],evidence_note="Observed in captured output")]
        usage={"claims_sha256":"hash","scope":"identical restricted Pod projection; not full verifier","model":"qwen2.5:3b","rows":[{"incident":"dev1","claim_id":"c1","status":"completed"}]}
        return [rows,"hash",gold,gold,gold,pred,pred,usage]
    def test_report(self):
        result=evaluate(*self.inputs(),resamples=5)
        self.assertEqual(result["decision"],"not_established")
        self.assertFalse(result["gates"]["all_scored_classes_present"])
    def test_hash(self):
        args=self.inputs();args[1]="wrong"
        with self.assertRaises(PermissionError): evaluate(*args,resamples=5)
    def test_coverage(self):
        args=self.inputs();args[-1]["rows"]=[]
        with self.assertRaises(ValueError): evaluate(*args,resamples=5)
