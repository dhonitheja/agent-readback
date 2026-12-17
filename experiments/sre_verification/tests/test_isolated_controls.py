import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from isolated_controls import execute

class IsolatedTests(unittest.TestCase):
    def test_outside_sandbox(self):
        with tempfile.TemporaryDirectory() as tmp, patch("isolated_controls.verify"), patch("isolated_controls.subprocess.run") as run:
            with self.assertRaises(PermissionError): execute(Path(tmp),Path(tmp)/"vault"/"heldout")
            run.assert_not_called()

    def test_freeze_failure(self):
        with patch("isolated_controls.verify",side_effect=PermissionError("changed")), patch("isolated_controls.subprocess.run") as run:
            with self.assertRaises(PermissionError): execute("data","data/sandbox/example")
            run.assert_not_called()

    def test_restricted_command(self):
        with tempfile.TemporaryDirectory() as tmp, patch("isolated_controls.verify") as verify, patch("isolated_controls.subprocess.run") as run:
            root=Path(tmp)
            case=root/"sandbox"/"example"
            case.mkdir(parents=True)
            run.return_value.stdout='{"results":[]}'
            self.assertEqual(execute(root,case),{"results":[]})
            args=run.call_args.args[0]
            self.assertIn("--read-only",args)
            self.assertIn("none",args)
            self.assertIn("65532:65532",args)
            self.assertEqual(args.count("--mount"),1)
            self.assertTrue(args[args.index("--mount")+1].endswith("target=/sandbox,readonly"))
            self.assertEqual(verify.call_count,2)
