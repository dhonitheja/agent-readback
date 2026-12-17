import unittest
from unittest.mock import patch
from signed_authorization import seal,unseal,attest,authorize,verified_payload
from provider_boundary import Price,maximum_cost,send_live

class SignedTests(unittest.TestCase):
    def test_forgery(self):
        key=b"a"*32
        record=seal({"decision":"approved"},key,"approval-v1")
        record["body"]["decision"]="changed"
        with self.assertRaises(PermissionError): unseal(record,key,"approval-v1")
    def test_domain_separation(self):
        key=b"a"*32
        with self.assertRaises(PermissionError): unseal(seal({},key,"telemetry-v1"),key,"approval-v1")
    @patch("signed_authorization.finding_ids",return_value={"finding"})
    @patch("signed_authorization.payload",return_value=b"safe")
    @patch("signed_authorization.fingerprint",return_value={"case":"test"})
    def test_approval(self,fp,payload,ids):
        a,b=b"a"*32,b"b"*32
        manifest=attest("case","audit",a)
        with self.assertRaises(PermissionError): authorize("case","audit",manifest,a,b,"reviewer","model",{})
        approval=authorize("case","audit",manifest,a,b,"reviewer","model",{"finding":"reviewed"})
        self.assertEqual(verified_payload("case","audit",manifest,approval,a,b,"model"),b"safe")
        with self.assertRaises(PermissionError): verified_payload("case","audit",manifest,approval,a,b,"other")
        with patch("signed_authorization.time.time",return_value=approval["body"]["expires"]):
            with self.assertRaises(PermissionError): verified_payload("case","audit",manifest,approval,a,b,"model")
        fp.return_value={"case":"changed"}
        with self.assertRaises(PermissionError): verified_payload("case","audit",manifest,approval,a,b,"model")
    def test_cost(self):
        self.assertEqual(maximum_cost(100,100,Price(1000000,2000000)),300)
        with self.assertRaises(ValueError): maximum_cost(0,100,Price(1,1))
    def test_live_denied(self):
        with self.assertRaises(PermissionError): send_live()
