import json
import tempfile
import unittest
from pathlib import Path
from sandbox import stage
from approval_gate import fingerprint,require_approval

class IntegrityTests(unittest.TestCase):
    def test_approval_bound_to_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw=root/"source"/"raw_data"
            raw.mkdir(parents=True)
            for n in ("k8s_states.json","logs.json","alert.json"):
                (raw/n).write_text("{}")
            case=stage(raw.parent,root/"sandbox","test",b"salt")
            audit=root/"audit.json"
            audit.write_text("{}")
            record=root/"approval.json"
            record.write_text(json.dumps({"decision":"approved","reviewer":"test","fingerprint":fingerprint(case,audit)}))
            self.assertTrue(require_approval(case,audit,record))
            audit.write_text('{"changed":true}')
            with self.assertRaises(PermissionError): require_approval(case,audit,record)
            (case/"logs.json").write_text('{"changed":true}')
            with self.assertRaises(ValueError): require_approval(case,audit,record)
