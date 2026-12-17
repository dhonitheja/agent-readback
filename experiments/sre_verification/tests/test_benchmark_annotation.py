import unittest
from benchmark_annotation import template,validate,agreement
class AnnotationTests(unittest.TestCase):
    def setUp(self):
        self.claims={("dev1","c1"):{},("dev1","c2"):{}}
        self.rows=[dict(r,verdict=v,evidence_note="Reviewed capture evidence manually") for r,v in zip(template(self.claims),["VERIFIED","CONTRADICTED"])]
    def test_blank(self):
        with self.assertRaises(ValueError): validate(self.claims,template(self.claims))
    def test_missing(self):
        with self.assertRaises(ValueError): validate(self.claims,self.rows[:1])
    def test_agreement(self):
        a=validate(self.claims,self.rows)
        self.assertEqual(agreement(a,a)["cohen_kappa"],1)
    def test_disagreement(self):
        a=validate(self.claims,self.rows)
        b=validate(self.claims,[dict(r,verdict="UNSUPPORTED") for r in self.rows])
        self.assertEqual(len(agreement(a,b)["disagreements"]),2)
