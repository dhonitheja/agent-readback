import unittest
from audit_dispositions import validate_resolutions,scan_canaries
from yaml_parser import parse_yaml_captures

class ReviewHardeningTests(unittest.TestCase):
    def test_dispositions(self):
        self.assertTrue(validate_resolutions(["a"],{"a":{"disposition":"false_positive","note":"Reviewed against the original capture."}}))
        for row in ("x",{"disposition":"unknown","note":"Reviewed against the original capture."}):
            with self.assertRaises(PermissionError): validate_resolutions(["a"],{"a":row})
    def test_canary(self):
        with self.assertRaises(PermissionError): scan_canaries(b'{"prompt":"PRIVATE-POD"}',["private-pod"])
        self.assertTrue(scan_canaries(b'{"entity":"entity_1"}',["private-pod"]))
    def test_yaml_preflight(self):
        for value in ("["*20000,"["*2000000):
            self.assertEqual(list(parse_yaml_captures({"kubectl get pods -o yaml":value})),[])
