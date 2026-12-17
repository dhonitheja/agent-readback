import unittest
import json
import tempfile
import hashlib
from pathlib import Path
from sandbox import stage
from secure_gateway import payload,approved_payload
from approval_gate import fingerprint

class GatewayTests(unittest.TestCase):
    def test_projection_and_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw=root/"source"/"raw_data"
            raw.mkdir(parents=True)
            doc={"kubectl get pods -n private-ns":"NAME READY STATUS RESTARTS AGE\nprivate-pod 1/1 Running 2 1m",
                 "kubectl get secret -n private-ns -o yaml":"kind: Secret\ndata: private-token"}
            (raw/"k8s_states.json").write_text(json.dumps(doc))
            (raw/"logs.json").write_text('{"log":"private-token"}')
            (raw/"alert.json").write_text("{}")
            case=stage(raw.parent,root/"sandbox","test",b"salt")
            audit=root/"audit.json"
            audit.write_text("{}")
            record=root/"approval.json"
            data=payload(case)
            self.assertNotIn(b"private",data)
            self.assertIn(b"entity_1",data)
            with self.assertRaises(PermissionError): approved_payload(case,audit,record)
            obj={"decision":"approved","reviewer":"test","fingerprint":fingerprint(case,audit),"payload_sha256":"wrong"}
            record.write_text(json.dumps(obj))
            with self.assertRaises(PermissionError): approved_payload(case,audit,record)
            obj["payload_sha256"]=hashlib.sha256(data).hexdigest()
            record.write_text(json.dumps(obj))
            self.assertEqual(approved_payload(case,audit,record),data)
            audit.write_text('{"changed":true}')
            with self.assertRaises(PermissionError): approved_payload(case,audit,record)
