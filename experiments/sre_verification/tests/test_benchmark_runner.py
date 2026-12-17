import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from benchmark_runner import load,manifest,predict
class RunnerTests(unittest.TestCase):
    def row(self):
        return {"incident":"dev1","claim_id":"c1","claim":{"namespace":"demo","kind":"Pod","name":"p","predicate":"pod_restart_count","expected":0}}
    def test_manifest(self):
        r=self.row()
        self.assertEqual(json.loads(manifest([r])[0]["claim_text"])["expected"],0)
    def test_reject_holdout(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"claims.json"
            p.write_text(json.dumps([dict(self.row(),incident="heldout1")]))
            with self.assertRaises(ValueError): load(p)
    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"claims.json"
            p.write_text(json.dumps([self.row(),self.row()]))
            with self.assertRaises(ValueError): load(p)
    def test_prediction(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"vault").mkdir()
            (root/"vault"/"development-freeze.json").write_text(json.dumps({"cases":{"a":{},"b":{},"c":{}}}))
            with patch("benchmark_runner.verify") as v,patch("benchmark_runner.evaluate",return_value=[{"result":{"verdict":"VERIFIED"}}]) as e:
                self.assertEqual(predict(root,[self.row()])[0]["verdict"],"VERIFIED")
                self.assertEqual(e.call_args.args[0],root/"sandbox"/"a")
                self.assertEqual(v.call_count,2)
