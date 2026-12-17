import unittest
from yaml_parser import parse_yaml_captures

class YamlTests(unittest.TestCase):
    def test_explicit_capture(self):
        doc = {"kubectl get pod api -n demo -o yaml": "kind: Pod\nmetadata:\n  name: api\n  namespace: demo\n"}
        self.assertEqual(list(parse_yaml_captures(doc))[0]["resource"]["metadata"]["name"], "api")
    def test_non_yaml_command(self):
        self.assertEqual(list(parse_yaml_captures({"kubectl get pods": "kind: Pod\nmetadata: {name: api}"})), [])
    def test_alias_rejected(self):
        self.assertEqual(list(parse_yaml_captures({"kubectl get pods -o yaml": "kind: Pod\nmetadata: &a {name: api}\nother: *a"})), [])
    def test_unsafe_tag(self):
        self.assertEqual(list(parse_yaml_captures({"kubectl get pods -o yaml": "!!python/object/apply:os.system ['echo unsafe']"})), [])
