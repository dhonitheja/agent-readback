import unittest
from claims import Claim,Verdict
from ownership_verifier import verify_ownership

class OwnershipTests(unittest.TestCase):
    def test_chain(self):
        def resource(kind,name,uid,parent=None):
            m={"namespace":"demo","name":name,"uid":uid}
            if parent:
                m["ownerReferences"]=[{"controller":True,"kind":parent[0],"name":parent[1],"uid":parent[2]}]
            return {"resource":{"kind":kind,"metadata":m},"command":"capture","item":0}
        d=resource("Deployment","d","1")
        r=resource("ReplicaSet","r","2",("Deployment","d","1"))
        p=resource("Pod","p","3",("ReplicaSet","r","2"))
        c=Claim("demo","Deployment","d","owns_pod","p")
        self.assertEqual(verify_ownership(c,[d,r,p])["verdict"],Verdict.VERIFIED)
        self.assertEqual(verify_ownership(c,[d,p])["verdict"],Verdict.INSUFFICIENT_TELEMETRY)
