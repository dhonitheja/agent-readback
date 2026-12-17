import tempfile
import unittest
from pathlib import Path
from incident_analysis import screen_metrics

class MetricScreenTests(unittest.TestCase):
    def test_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(screen_metrics(Path(tmp)/"missing.csv")["status"],"missing")
    def test_outlier(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"metrics.csv"
            values=[9,10,11]*4+[100]
            p.write_text("time,cpu\n"+"\n".join(f"{i},{v}" for i,v in enumerate(values)))
            r=screen_metrics(p)
            self.assertEqual(r["flag_count"],1)
            self.assertEqual(r["flags"][0]["evidence"]["row"],14)
    def test_constant(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"metrics.csv"
            p.write_text("time,cpu\n"+"\n".join(f"{i},10" for i in range(12)))
            self.assertEqual(screen_metrics(p)["status"],"no_eligible_series")
