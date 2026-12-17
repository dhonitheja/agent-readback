import hashlib
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from public_authorization import DOMAINS,canonical
from host_signer import issue
from provider_gateway_v2 import build_request,restricted_payload,rehearse
from budget_controller import Budget

class GatewayV2Tests(unittest.TestCase):
    def test_restricted(self):
        with self.assertRaises(PermissionError):
            restricted_payload(b'{"secret":"private-pod"}')
    def test_signed_rehearsal(self):
        data=canonical({"schema":"restricted-observations-v1","observations":[]})
        telemetry=b"fixture"
        request=build_request(data,"mock-v2",512)
        records,keys={},{}
        parent=None
        for domain,value in zip(DOMAINS,(telemetry,data,request)):
            key=Ed25519PrivateKey.generate()
            keys[domain]=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
            records[domain]=issue(key,domain,value,"mock-v2",parent)
            parent=hashlib.sha256(canonical(records[domain])).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            ledger=Budget.initialize(Path(tmp)/"budget.sqlite")
            args=dict(data=data,telemetry_attestation=telemetry,records=records,keys=keys,ledger=ledger)
            with self.assertRaises(PermissionError): rehearse(**args,output_bound=513)
            self.assertEqual(ledger.reserved(),0)
            self.assertEqual(rehearse(**args)["external_calls"],0)
            with self.assertRaises(PermissionError): rehearse(**args)
