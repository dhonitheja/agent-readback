import unittest
from diagnostic_narrative import inspect

class DiagnosticNarrativeTests(unittest.TestCase):
    def test_actual_model_error(self):
        rows=[{"id":"signal_1","kind":"log_keyword_count","category":"connection_refused","value":126},
              {"id":"signal_2","kind":"log_keyword_count","category":"error","value":131}]
        out=inspect("The 'error' category signals having a total of 131 occurrences. The 'connection_refused' category has only 2 occurrences.",{"signals":rows},{"signal_1":[{"file":"logs.json"}],"signal_2":[]})
        self.assertEqual(out["contradictions"],1)
        self.assertEqual(out["assertions"][1]["observed_selected"],126)
        self.assertEqual(out["assertions"][1]["evidence"],[{"file":"logs.json"}])
        self.assertFalse(out["summary_verified"])
    def test_partial_projection(self):
        out=inspect("The error category has 200 occurrences.",{"signals":[{"id":"s","kind":"log_keyword_count","category":"error","value":10}]},{"s":[]})
        self.assertEqual(out["assertions"][0]["verdict"],"INSUFFICIENT_TELEMETRY")
    def test_unknown(self):
        self.assertFalse(inspect("The network failed.",{"signals":[]},{})["summary_verified"])
