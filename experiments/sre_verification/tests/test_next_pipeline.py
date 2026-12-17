import json
import tempfile
import unittest
from pathlib import Path
from sandbox import stage
from negative_pipeline import run_controls
from incident_report import write_report
from budget_controller import Budget

class NextPipelineTests(unittest.TestCase):
    def test_controls_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw=root/"source"/"raw_data"
            raw.mkdir(parents=True)
            (raw/"k8s_states.json").write_text(json.dumps({"kubectl get pods -n demo":"NAME READY STATUS RESTARTS AGE\npod-a 1/1 Running 2 1m"}))
            (raw/"logs.json").write_text("{}")
            (raw/"alert.json").write_text("{}")
            case=stage(raw.parent,root/"sandbox","test",b"salt")
            out=run_controls(case)
            self.assertEqual([x["result"]["verdict"] for x in out["results"]],out["expected"])
            write_report(out,root/"reports")
            self.assertIn("CONTRADICTED",(root/"reports"/"report.html").read_text(encoding="utf-8"))
    def test_budget_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"budget.db"
            b=Budget(path)
            b.reserve("first",26_000_000)
            with self.assertRaises(PermissionError): b.reserve("second",2_000_000)
            self.assertEqual(Budget(path).reserved(),26_000_000)
            with self.assertRaises(ValueError): b.reserve("invalid",-1)
