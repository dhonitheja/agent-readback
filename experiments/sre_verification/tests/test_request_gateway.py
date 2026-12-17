import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from budget_controller import Budget
from request_gateway import envelope,approve_request,rehearse

class RequestGatewayTests(unittest.TestCase):
    def test_rehearsal_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ledger=Budget.initialize(root/"mock.sqlite")
            key=b"a"*32
            data=b'{"observations":[]}'
            approval={"fixture":True}
            request=envelope("mock","inspect",data,100)
            signed=approve_request(request,approval,key)
            args=dict(case=root,audit=root,manifest={},approval=approval,integrity_key=b"b"*32,
                      approval_key=key,model="mock",prompt="inspect",output_bound=100,
                      request_approval=signed,ledger=ledger,audit_dir=root/"audit")
            with patch("request_gateway.verified_payload",return_value=data):
                with self.assertRaises(PermissionError):
                    rehearse(**{**args,"prompt":"changed"})
                self.assertEqual(ledger.reserved(),0)
                result=rehearse(**args)
                self.assertEqual(result["external_calls"],0)
                self.assertGreater(ledger.reserved(),0)
                with self.assertRaises(FileExistsError): rehearse(**args)
    def test_output_bound(self):
        with self.assertRaises(ValueError): envelope("mock","inspect",b"{}",4097)
