import unittest
from claims import Claim, Verdict
from config_verifier import verify_config

class ConfigTests(unittest.TestCase):
    def test_selector(self):
        s={"kind":"Service","metadata":{"namespace":"demo","name":"svc"},"spec":{"selector":{"app":"api"}}}
        p={"kind":"Pod","metadata":{"namespace":"demo","name":"pod","labels":{"app":"api"}}}
        captures=[{"resource":x,"command":"capture","item":i} for i,x in enumerate([s,p])]
        c=Claim("demo","Service","svc","selects_pod","pod")
        self.assertEqual(verify_config(c,captures)["verdict"],Verdict.VERIFIED)
        p["metadata"]["labels"]["app"]="other"
        self.assertEqual(verify_config(c,captures)["verdict"],Verdict.CONTRADICTED)
        self.assertEqual(verify_config(c,captures[:1])["verdict"],Verdict.INSUFFICIENT_TELEMETRY)
