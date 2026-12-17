import hashlib
import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from host_signer import issue
from public_authorization import DOMAINS,canonical,verify_chain

class PublicAuthorizationTests(unittest.TestCase):
    def test_chain(self):
        keys={}
        records={}
        parent=None
        for domain,data in zip(DOMAINS,(b"telemetry",b"payload",b"request")):
            key=Ed25519PrivateKey.generate()
            keys[domain]=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
            records[domain]=issue(key,domain,data,"mock",parent)
            parent=hashlib.sha256(canonical(records[domain])).hexdigest()
        self.assertTrue(verify_chain(records,keys,b"request",b"telemetry",b"payload","mock"))
        with self.assertRaises(PermissionError):
            verify_chain(records,keys,b"changed",b"telemetry",b"payload","mock")
        with self.assertRaises(PermissionError):
            verify_chain(records,dict.fromkeys(DOMAINS,keys[DOMAINS[0]]),b"request",b"telemetry",b"payload","mock")
