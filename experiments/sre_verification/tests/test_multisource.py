import tempfile
import unittest
from pathlib import Path
from claims import Claim, Verdict
from log_adapter import verify_log
from metrics_adapter import verify_metric

class MultiSourceTests(unittest.TestCase):
    def test_log_list(self):
        c = Claim("demo", "LogStream", "api", "log_contains", "request timeout")
        self.assertEqual(verify_log(c, {"demo/api": ["request timeout"]})["verdict"], Verdict.LITERAL_PRESENT)
    def test_log_absence(self):
        c = Claim("demo", "LogStream", "api", "log_contains", "request timeout")
        self.assertEqual(verify_log(c, {"demo/api": "ready"})["verdict"], Verdict.INSUFFICIENT_TELEMETRY)
    def test_log_wrong_stream(self):
        c = Claim("demo", "LogStream", "api", "log_contains", "request timeout")
        self.assertEqual(verify_log(c, {"demo/other": "request timeout"})["verdict"], Verdict.INSUFFICIENT_TELEMETRY)
    def test_short_literal(self):
        c = Claim("demo", "LogStream", "api", "log_contains", "a")
        self.assertEqual(verify_log(c, {"demo/api":"anything"})["verdict"], Verdict.NOT_VERIFIABLE)
    def test_negated_literal_not_factual(self):
        c = Claim("demo", "LogStream", "api", "log_contains", "request timeout")
        self.assertEqual(verify_log(c, {"demo/api":"no request timeout observed"})["verdict"], Verdict.LITERAL_PRESENT)
    def test_word_boundary(self):
        c = Claim("demo", "LogStream", "api", "log_contains", "request timeout")
        self.assertEqual(verify_log(c, {"demo/api":"request timeouts"})["verdict"], Verdict.INSUFFICIENT_TELEMETRY)
    def test_metric(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "metrics.csv"
            p.write_text("namespace,series,timestamp,value,unit\ndemo,cpu,t1,80,percent\n")
            c = Claim("demo", "MetricSeries", "cpu", "sample_equals", "90 percent", time_scope="t1")
            self.assertEqual(verify_metric(c, p)["verdict"], Verdict.CONTRADICTED)
    def test_unknown_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "metrics.csv"
            p.write_text("unknown,value\nx,80\n")
            c = Claim("demo", "MetricSeries", "cpu", "sample_equals", "80 percent", time_scope="t1")
            self.assertEqual(verify_metric(c, p)["verdict"], Verdict.INSUFFICIENT_TELEMETRY)
