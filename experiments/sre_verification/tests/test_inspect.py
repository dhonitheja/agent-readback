import unittest
from inspect_telemetry import describe

class InspectionTests(unittest.TestCase):
    def test_no_values_or_keys(self):
        result = describe({"secret_label": "secret_value", "other": []})
        self.assertEqual(result, {"type": "object", "size": 2,
                                 "child_types": {"str": 1, "list": 1}})
    def test_array(self):
        self.assertEqual(describe([{}, {}])["child_types"], {"dict": 2})
    def test_scalar(self):
        self.assertEqual(describe("private"), {"type": "str"})
