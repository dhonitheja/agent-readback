import json
import tempfile
import unittest
from pathlib import Path
from sandbox import stage
from orchestrator import run, verdict_counts

class PipelineTests(unittest.TestCase):
    def test_mock_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw=root/"source"/"raw_data"
            raw.mkdir(parents=True)
            (raw/"k8s_states.json").write_text(json.dumps({"kubectl get pods -n demo":"NAME READY STATUS RESTARTS AGE\npod-a 1/1 Running 2 1m"}))
            (raw/"logs.json").write_text("{}")
            (raw/"alert.json").write_text("{}")
            case=stage(raw.parent,root/"sandbox","test",b"salt")
            output=run(case)
            self.assertEqual(verdict_counts(output),{"VERIFIED":2})
            self.assertEqual(output["mode"],"mock")
