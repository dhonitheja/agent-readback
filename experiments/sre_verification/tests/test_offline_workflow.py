import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from sandbox import stage
from host_signer import issue
from public_authorization import DOMAINS,canonical
from anchored_ledger import AnchoredLedger
from offline_workflow import prepare,run

class OfflineWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        raw=root/"source"/"raw_data"
        raw.mkdir(parents=True)
        doc={"kubectl get pods -n private-ns":"NAME READY STATUS RESTARTS AGE\nprivate-pod 1/1 Running 2 1m"}
        (raw/"k8s_states.json").write_text(json.dumps(doc))
        (raw/"logs.json").write_text("{}")
        (raw/"alert.json").write_text("{}")
        self.case=stage(raw.parent,root/"sandbox","test",b"salt")
        self.audit=root/"audit.json"
        finding={"field":"fixture"}
        self.audit.write_text(json.dumps({self.case.name:[finding]}))
        self.ids={hashlib.sha256(canonical(finding)).hexdigest()}
        self.resolutions={i:{"disposition":"false_positive","note":"Reviewed against synthetic fixture."} for i in self.ids}
        self.ledger=AnchoredLedger.initialize(root/"ledger.db",b"k"*32,root/"checkpoint")

    def signed(self):
        att,data,request,_=prepare(self.case,self.audit,self.ids,self.resolutions)
        records,keys={},{}
        parent=None
        for domain,value in zip(DOMAINS,(att,data,request)):
            key=Ed25519PrivateKey.generate()
            keys[domain]=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
            records[domain]=issue(key,domain,value,"mock-v2",parent)
            parent=hashlib.sha256(canonical(records[domain])).hexdigest()
        return records,keys

    def test_success_and_replay(self):
        records,keys=self.signed()
        args=(self.case,self.audit,self.ids,self.resolutions,records,keys,self.ledger)
        result=run(*args)
        self.assertEqual(result["external_calls"],0)
        self.assertTrue(result["results"])
        self.assertEqual(self.ledger.reserved(),0)
        self.assertEqual(self.ledger.recover(),{})
        with self.assertRaises(PermissionError): run(*args)

    def test_omitted_findings(self):
        with self.assertRaises(PermissionError): prepare(self.case,self.audit,set(),{})

    def test_changed_audit(self):
        records,keys=self.signed()
        self.audit.write_text(json.dumps({self.case.name:[]}))
        with self.assertRaises(PermissionError): run(self.case,self.audit,set(),{},records,keys,self.ledger)
        self.assertEqual(self.ledger.reserved(),0)
