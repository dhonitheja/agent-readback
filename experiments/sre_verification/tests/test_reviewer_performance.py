import unittest
import tempfile
import json
from pathlib import Path
from reviewer_dashboard import review_excerpts, export_rows
from benchmark_pipeline import performance

class ReviewerPerformanceTests(unittest.TestCase):
    def test_container_scope(self):
        c={"kind":"Pod","namespace":"demo","name":"pod","container":"server"}
        doc={"kubectl describe pod pod -n demo":"Containers:\n  server:\n    State: Running\n    Ready: True\n    Restart Count: 2\n    Environment:\n      SECRET: private\n  other:\n    Restart Count: 99\nConditions:\n",
             "kubectl describe pod pod -n other":"Containers:\n  server:\n    Restart Count: 88"}
        out=" ".join(review_excerpts(doc,c))
        self.assertIn("Restart Count: 2",out)
        for value in ("private","SECRET","99","88"):
            self.assertNotIn(value,out)
    def test_table_scope(self):
        c={"kind":"Pod","namespace":"demo","name":"pod","container":None}
        doc={"kubectl get pods -n demo -o wide":"pod 1/1 Running 0 5m private-ip\nother 1/1 Running 0 5m"}
        out=" ".join(review_excerpts(doc,c))
        self.assertIn("pod 1/1 Running 0 5m",out)
        self.assertNotIn("private-ip",out)
        self.assertNotIn("other",out)
    def test_export(self):
        claims={("dev1","c1"):{"incident":"dev1","claim_id":"c1","claim_text":"Example"}}
        row={"incident":"dev1","claim_id":"c1","verdict":"VERIFIED","evidence_note":"Observed matching status"}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"review.json"
            with self.assertRaises(ValueError):
                export_rows(claims,{},path)
            self.assertFalse(path.exists())
            export_rows(claims,{("dev1","c1"):row},path)
            self.assertEqual(json.loads(path.read_bytes()),[row])
            with self.assertRaises(FileExistsError):
                export_rows(claims,{("dev1","c1"):row},path)
    def test_performance(self):
        r=performance([{"status":"completed","elapsed_seconds":1,"prompt_tokens":10,"output_tokens":2},
                       {"status":"completed","elapsed_seconds":3,"prompt_tokens":20},
                       {"status":"inference_failed","elapsed_seconds":99}])
        self.assertEqual(r["mean_seconds"],2)
        self.assertEqual(r["p95_seconds"],3)
        self.assertEqual(r["prompt_tokens_total"],30)
        self.assertEqual(r["output_tokens_samples"],1)
    def test_missing_performance(self):
        r=performance([{"status":"completed","elapsed_seconds":float("nan")}])
        self.assertIsNone(r["p95_seconds"])
        self.assertIsNone(r["prompt_tokens_total"])
        self.assertEqual(r["latency_samples"],0)
