import tempfile
import unittest
from pathlib import Path
from interactive_audit import collect

class AuditReviewTests(unittest.TestCase):
    def test_explicit_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            case=Path(tmp)
            (case/"k8s_states.json").write_text('{"get pods":"app cartservice"}')
            row={"file":"k8s_states.json","term":"app cartservice","type":"label_overlap"}
            answers=iter(["1","Reviewed ordinary application label."])
            output=collect(case,[row],ask=lambda _:next(answers),show=lambda _:None)
            self.assertEqual(next(iter(output.values()))["disposition"],"false_positive")
    def test_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            case=Path(tmp)
            (case/"logs.json").write_text("{}")
            with self.assertRaises(PermissionError):
                collect(case,[{"file":"logs.json","term":"example"}],ask=lambda _:"q",show=lambda _:None)
