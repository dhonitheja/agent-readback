import json
import tempfile
import unittest
from pathlib import Path
from isolate_holdout import isolate

class IsolationTests(unittest.TestCase):
    def fixture(self,root):
        (root/"vault").mkdir()
        (root/"sandbox").mkdir()
        rows=[]
        for i in range(10):
            key=format(i,"064x")
            (root/"sandbox"/key).mkdir()
            rows.append({"opaque_id":key,"split":"development" if i<3 else "held_out"})
        (root/"vault"/"pilot_manifest.json").write_text(json.dumps({"cases":rows}))
    def test_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.fixture(root)
            self.assertEqual(isolate(root)["held_out"],7)
            self.assertEqual(len(list((root/"sandbox").iterdir())),3)
            self.assertEqual(len(list((root/"vault"/"heldout_captures").iterdir())),7)
            self.assertEqual(isolate(root)["development"],3)
    def test_unexpected_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.fixture(root)
            (root/"sandbox"/"unexpected").mkdir()
            with self.assertRaises(ValueError): isolate(root)
            self.assertEqual(len(list((root/"sandbox").iterdir())),11)
