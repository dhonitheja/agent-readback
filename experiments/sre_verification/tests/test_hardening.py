import unittest
import tempfile
from pathlib import Path
from incident_analysis import screen_metrics
from yaml_parser import parse_yaml_captures
from secure_gateway import project_with_mapping
from entity_mapping import mapping

class HardeningTests(unittest.TestCase):
    def screen(self,values):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"metrics.csv"
            p.write_text("time,cpu\n"+"\n".join(f"{i},{v}" for i,v in enumerate(values)))
            return screen_metrics(p)
    def test_zero_baseline(self):
        r=self.screen([0]*11+[100])
        self.assertEqual(r["flag_count"],1)
        self.assertEqual(r["flags"][0]["method"],"constant_baseline_departure")
    def test_invalid_numeric(self):
        self.assertEqual(self.screen([0]*11+["1_000"])["skipped_series"][0]["reason"],"invalid_numeric")
    def test_monotonic(self):
        self.assertEqual(self.screen(list(range(12)))["flag_count"],0)
    def test_deep_yaml(self):
        self.assertEqual(list(parse_yaml_captures({"kubectl get pods -o yaml":"["*1000+"]"*1000})),[])
    def test_mapping_parity(self):
        doc={"kubectl get pods -n default":"NAME READY STATUS RESTARTS AGE\npod 1/1 Running 0 1m"}
        payload,aliases=project_with_mapping(doc)
        self.assertEqual(aliases,mapping(doc))
        self.assertEqual({r["entity"] for r in payload["observations"]},set(aliases))
