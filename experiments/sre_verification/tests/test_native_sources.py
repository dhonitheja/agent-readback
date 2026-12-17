import unittest
import tempfile
from pathlib import Path
from claims import Claim, Verdict
from log_adapter import verify_log
from metrics_adapter import verify_metric

class NativeTests(unittest.TestCase):
    def test_previous_stream(self):
        c = Claim("capture", "LogStream", "nacos.previous", "log_contains", "request timeout")
        self.assertEqual(verify_log(c, {"nacos": "request timeout", "nacos.previous": "ready"})["verdict"], Verdict.INSUFFICIENT_TELEMETRY)
        self.assertEqual(verify_log(c, {"nacos.previous": "request timeout"})["verdict"], Verdict.LITERAL_PRESENT)

    def test_native_list(self):
        c = Claim("capture", "LogStream", "adservice", "log_contains", "request timeout")
        r = verify_log(c, {"adservice": ["ready", "request timeout"]})
        self.assertEqual(r["verdict"], Verdict.LITERAL_PRESENT)
        self.assertEqual(r["evidence"][0]["entry"], 1)

    def test_wide(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "metrics.csv"
            p.write_text("time,adservice-cpu\nt1,0.5\n")
            for value, verdict in [("0.5 raw", Verdict.VERIFIED), ("0.6 raw", Verdict.CONTRADICTED), ("50 percent", Verdict.INSUFFICIENT_TELEMETRY)]:
                c = Claim("capture", "MetricSeries", "adservice-cpu", "sample_equals", value, time_scope="t1")
                self.assertEqual(verify_metric(c, p)["verdict"], verdict)

    def test_duplicate_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "metrics.csv"
            p.write_text("time,adservice-cpu\nt1,0.5\nt1,0.5\n")
            c = Claim("capture", "MetricSeries", "adservice-cpu", "sample_equals", "0.5 raw", time_scope="t1")
            self.assertEqual(verify_metric(c, p)["verdict"], Verdict.INSUFFICIENT_TELEMETRY)
