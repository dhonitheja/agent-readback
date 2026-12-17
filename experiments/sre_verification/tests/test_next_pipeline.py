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
            b=Budget.initialize(path)
            b.reserve("first",26_000_000)
            with self.assertRaises(PermissionError): b.reserve("second",2_000_000)
            self.assertEqual(Budget(path).reserved(),26_000_000)
            with self.assertRaises(ValueError): b.reserve("invalid",-1)

    def test_duplicate_reservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            b=Budget.initialize(Path(tmp)/"budget.db")
            b.reserve("same",100)
            with self.assertRaises(PermissionError): b.reserve("same",100)
            self.assertEqual(b.reserved(),100)
    def test_missing_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"budget.db"
            with self.assertRaises(PermissionError): Budget(path)
            b=Budget.initialize(path)
            b.reserve("first",100)
            path.unlink()
            with self.assertRaises(PermissionError): b.reserve("second",100)
            with self.assertRaises(FileExistsError): Budget.initialize(path)
    def test_concurrent_cap(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as tmp:
            b=Budget.initialize(Path(tmp)/"budget.db")
            def attempt(i):
                try:
                    b.reserve(str(i),1_000_000)
                    return 1
                except PermissionError:
                    return 0
            with ThreadPoolExecutor(max_workers=8) as pool:
                self.assertEqual(sum(pool.map(attempt,range(40))),27)
            self.assertEqual(b.reserved(),27_000_000)
