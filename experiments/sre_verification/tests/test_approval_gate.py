import tempfile
import unittest
from pathlib import Path
from approval_gate import require_approval

class ApprovalTests(unittest.TestCase):
    def test_missing_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            with self.assertRaises(PermissionError):
                require_approval(p, p/"audit.json", p/"approval.json")
    def test_rejected_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            record = p/"approval.json"
            record.write_text('{"decision":"rejected","reviewer":"human"}')
            with self.assertRaises(PermissionError):
                require_approval(p, p/"audit.json", record)
