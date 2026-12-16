import tempfile
import unittest
from pathlib import Path
from sandbox import stage, REQUIRED
from audit import scan

class AuditTests(unittest.TestCase):
    def test_overlap_preserves_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "source/raw_data"
            raw.mkdir(parents=True)
            for name in REQUIRED:
                (raw / name).write_text('{"message":"OOM killed"}')
            target = stage(raw.parent, root / "sandbox", "case", b"salt")
            hits = scan(target, [{"root_cause":"oom_killed"}])
            self.assertEqual(len(hits), 3)
            self.assertIn("OOM killed", (target / "logs.json").read_text())
