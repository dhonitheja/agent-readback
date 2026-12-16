import tempfile
import unittest
from pathlib import Path
from sandbox import stage, check, REQUIRED

class SandboxTests(unittest.TestCase):
    def test_allowlist_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "original"
            raw = source / "raw_data"
            raw.mkdir(parents=True)
            for name in REQUIRED:
                (raw / name).write_text("{}")
            (source / "metadata.json").write_text("SECRET_CANARY")
            (raw / "extra.json").write_text("SECRET_CANARY")
            target = stage(source, root / "sandbox", "fault/category", b"test-salt")
            self.assertEqual(len(target.name), 64)
            self.assertEqual(set(check(target)), REQUIRED)
            self.assertFalse((target / "metadata.json").exists())
            (target / "logs.json").write_text("[]")
            with self.assertRaises(ValueError):
                check(target)

    def test_missing_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "source" / "raw_data").mkdir(parents=True)
            with self.assertRaises(ValueError):
                stage(root / "source", root / "sandbox", "case", b"salt")
