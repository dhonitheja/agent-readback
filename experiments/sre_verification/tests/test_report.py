import json
import tempfile
import unittest
from pathlib import Path
from claims import Claim, Verdict
from report import evaluate
from sandbox import stage

class ReportTests(unittest.TestCase):
    def test_captured_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "source/raw_data"
            raw.mkdir(parents=True)
            doc = {"kubectl get pods -n demo": "NAME READY STATUS RESTARTS AGE\napi 1/1 Running 0 1m"}
            for name, value in [("k8s_states.json", doc), ("logs.json", {}), ("alert.json", {})]:
                (raw / name).write_text(json.dumps(value), encoding="utf-8")
            case = stage(root / "source", root / "sandbox", "test", b"salt")
            result = evaluate(case, [Claim("demo", "Pod", "api", "pod_restart_count", 0)])[0]["result"]
            self.assertEqual(result["verdict"], Verdict.VERIFIED)
            self.assertEqual(result["evidence"][0]["line"], 2)
