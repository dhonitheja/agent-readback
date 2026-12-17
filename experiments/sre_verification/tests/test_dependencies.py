import unittest
from dependency_resolver import service_selects, controlled_by

class DependencyTests(unittest.TestCase):
    def test_selector(self):
        s = {"kind":"Service","metadata":{"namespace":"a"},"spec":{"selector":{"app":"api"}}}
        p = {"kind":"Pod","metadata":{"namespace":"a","labels":{"app":"api"}}}
        self.assertTrue(service_selects(s,p))
        p["metadata"]["namespace"]="b"
        self.assertFalse(service_selects(s,p))
    def test_empty_selector(self):
        s = {"kind":"Service","metadata":{"namespace":"a"},"spec":{"selector":{}}}
        p = {"kind":"Pod","metadata":{"namespace":"a","labels":{}}}
        self.assertIsNone(service_selects(s,p))
    def test_owner_uid(self):
        parent = {"kind":"ReplicaSet","metadata":{"namespace":"a","uid":"1","name":"rs"}}
        child = {"metadata":{"namespace":"a","ownerReferences":[{"controller":True,"uid":"2","kind":"ReplicaSet","name":"rs"}]}}
        self.assertFalse(controlled_by(child,parent))
        child["metadata"]["ownerReferences"][0]["uid"]="1"
        self.assertTrue(controlled_by(child,parent))
