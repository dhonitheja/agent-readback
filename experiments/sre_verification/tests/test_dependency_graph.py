import unittest
from dependency_graph import build, correlate

def obj(kind,name,ns="demo",**metadata):
    return {"kind":kind,"metadata":{"name":name,"namespace":ns,**metadata}}

class GraphTests(unittest.TestCase):
    def test_selector(self):
        svc=obj("Service","web")
        svc["spec"]={"selector":{"app":"web"}}
        pod=obj("Pod","p",labels={"app":"web"})
        other=obj("Pod","p","other",labels={"app":"web"})
        g=build({"items":[svc,pod,other]})
        self.assertEqual(len(g["edges"]),1)
        self.assertEqual(g["edges"][0]["strength"],"label_selector")
        self.assertTrue(g["edges"][0]["evidence"])
    def test_uid(self):
        rs=obj("ReplicaSet","rs",uid="r1")
        pod=obj("Pod","p",ownerReferences=[{"controller":True,"kind":"ReplicaSet","name":"rs","uid":"r1"}])
        self.assertEqual(build({"items":[rs,pod]})["edges"][0]["strength"],"uid_backed")
        rs["metadata"]["uid"]="r2"
        self.assertEqual(build({"items":[rs,pod]})["edges"],[])
    def test_no_runtime_inference(self):
        g=build({"items":[obj("Pod","frontend")]})
        c=correlate(g,[{"observation":{"id":"s1"},"evidence":[{"file":"logs.json","stream":"frontend"}]}])
        self.assertEqual(c["confirmed_affected_resources"],[])
        self.assertEqual(c["potential_blast_radius"],"not_established")
        self.assertEqual(g["runtime_dependencies"],[])
