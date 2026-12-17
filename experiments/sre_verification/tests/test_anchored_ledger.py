import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from anchored_ledger import AnchoredLedger

class AnchoredLedgerTests(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger=AnchoredLedger.initialize(Path(tmp)/"ledger.db",b"k"*32)
            ledger.reserve("a",27_000_000)
            with self.assertRaises(PermissionError): ledger.reserve("b",1)
            self.assertIn("a",ledger.recover())
            ledger.settle("a",100)
            ledger.reserve("b",100)
            ledger.void("b")
            self.assertEqual(ledger.reserved(),100)
            with self.assertRaises(PermissionError): ledger.reserve("b",1)
    def test_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"ledger.db"
            ledger=AnchoredLedger.initialize(path,b"k"*32)
            ledger.reserve("a",100)
            with closing(sqlite3.connect(path)) as db,db:
                db.execute("UPDATE state SET body=?", (b'{}',))
            with self.assertRaises(PermissionError): ledger.reserved()
