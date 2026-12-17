import tempfile
import unittest
from pathlib import Path
from claims import Claim, Verdict
from log_adapter import verify_log
from metrics_adapter import verify_metric
from config_verifier import verify_config
from ownership_verifier import verify_ownership

class V2MultiSourceTests(unittest.TestCase):
    def test_log_controls(self):
        c = Claim("demo", "LogStream", "api", "log_contains", "request timeout")
        for logs, expected in [
            ({"demo/api": "request timeout"}, Verdict.LITERAL_PRESENT),
            ({"demo/api": "no request timeout observed"}, Verdict.LITERAL_PRESENT),
            ({"demo/other": "request timeout"}, Verdict.INSUFFICIENT_TELEMETRY),
            ({"demo/api": "ready"}, Verdict.INSUFFICIENT_TELEMETRY),
        ]:
            with self.subTest(expected=expected, logs=logs):
                self.assertEqual(verify_log(c, logs)["verdict"], expected)

    def metric(self, rows, expected="80 percent", timestamp="t1"):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "metrics.csv"
            p.write_text("namespace,series,timestamp,value,unit\n" + rows, encoding="utf-8")
            return verify_metric(Claim("demo", "MetricSeries", "cpu", "sample_equals",
                                       expected, time_scope=timestamp), p)["verdict"]

    def test_metric_match(self):
        self.assertEqual(self.metric("demo,cpu,t1,80,percent\n"), Verdict.VERIFIED)

    def test_metric_mismatch(self):
        self.assertEqual(self.metric("demo,cpu,t1,81,percent\n"), Verdict.CONTRADICTED)

    def test_metric_conflict(self):
        self.assertEqual(self.metric("demo,cpu,t1,80,percent\ndemo,cpu,t1,90,percent\n"), Verdict.INSUFFICIENT_TELEMETRY)

    def test_metric_wrong_timestamp(self):
        self.assertEqual(self.metric("demo,cpu,t2,80,percent\n"), Verdict.INSUFFICIENT_TELEMETRY)

    def test_metric_wrong_unit(self):
        self.assertEqual(self.metric("demo,cpu,t1,80,bytes\n"), Verdict.INSUFFICIENT_TELEMETRY)

    def test_metric_nonfinite(self):
        self.assertEqual(self.metric("demo,cpu,t1,NaN,percent\n"), Verdict.INSUFFICIENT_TELEMETRY)

    def test_selector_controls(self):
        s = {"kind":"Service","metadata":{"namespace":"demo","name":"svc"},"spec":{"selector":{"app":"api"}}}
        p = {"kind":"Pod","metadata":{"namespace":"demo","name":"pod","labels":{"app":"api"}}}
        captures = [{"resource":x,"command":"synthetic","item":i} for i,x in enumerate([s,p])]
        c = Claim("demo","Service","svc","selects_pod","pod")
        self.assertEqual(verify_config(c,captures)["verdict"], Verdict.VERIFIED)
        p["metadata"]["labels"]["app"] = "other"
        self.assertEqual(verify_config(c,captures)["verdict"], Verdict.CONTRADICTED)
        self.assertEqual(verify_config(c,captures[:1])["verdict"], Verdict.INSUFFICIENT_TELEMETRY)

    def test_ownership_uid_controls(self):
        def resource(kind,name,uid,parent=None):
            m = {"namespace":"demo","name":name,"uid":uid}
            if parent:
                m["ownerReferences"] = [{"controller":True,"kind":parent[0],"name":parent[1],"uid":parent[2]}]
            return {"resource":{"kind":kind,"metadata":m},"command":"synthetic","item":0}
        d = resource("Deployment","d","1")
        r = resource("ReplicaSet","r","2",("Deployment","d","1"))
        p = resource("Pod","p","3",("ReplicaSet","r","2"))
        c = Claim("demo","Deployment","d","owns_pod","p")
        self.assertEqual(verify_ownership(c,[d,r,p])["verdict"], Verdict.VERIFIED)
        p["resource"]["metadata"]["ownerReferences"][0]["uid"] = "wrong"
        self.assertEqual(verify_ownership(c,[d,r,p])["verdict"], Verdict.INSUFFICIENT_TELEMETRY)
        self.assertEqual(verify_ownership(c,[d,p])["verdict"], Verdict.INSUFFICIENT_TELEMETRY)
