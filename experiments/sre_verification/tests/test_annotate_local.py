import unittest
from annotate_local import author,annotate
class LocalAnnotationTests(unittest.TestCase):
    def test_author(self):
        answers=iter(["heldout1","dev1",'{"namespace":"demo","kind":"Pod","name":"p","predicate":"pod_restart_count","expected":0}',""])
        rows=author(lambda _:next(answers))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["incident"],"dev1")
    def test_empty(self):
        with self.assertRaises(ValueError): author(lambda _:"")
    def test_annotate(self):
        answers=iter(["bad","VERIFIED","short","Reviewed capture line number 10"])
        rows=annotate({("dev1","c1"):{"claim_text":"Example"}},lambda _:next(answers))
        self.assertEqual(rows[0]["verdict"],"VERIFIED")
