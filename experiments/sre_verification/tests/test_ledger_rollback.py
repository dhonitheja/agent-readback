import tempfile
import unittest
from pathlib import Path
from anchored_ledger import AnchoredLedger

class RollbackTests(unittest.TestCase):
    def test_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"ledger.db"
            anchor=root/"checkpoint"
            ledger=AnchoredLedger.initialize(path,b"k"*32,anchor)
            old=path.read_bytes()
            ledger.reserve("a",100)
            self.assertEqual(ledger.reserved(),100)
            path.write_bytes(old)
            with self.assertRaises(PermissionError): ledger.reserved()
    def test_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            anchor=root/"checkpoint"
            ledger=AnchoredLedger.initialize(root/"ledger.db",b"k"*32,anchor)
            anchor.unlink()
            with self.assertRaises(PermissionError): ledger.reserved()
