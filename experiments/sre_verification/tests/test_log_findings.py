import unittest
from log_findings import findings

class LogFindingsTests(unittest.TestCase):
    def test_stream_evidence(self):
        rows=findings({"a":["error connection refused","timeout"],"b":"normal"})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["counts"]["error"],1)
        self.assertEqual(rows[0]["counts"]["connection_refused"],1)
        self.assertEqual(rows[0]["evidence"]["timeout"][0]["entry"],1)
    def test_bounded_evidence(self):
        row=findings({"a":"error\n"*10})[0]
        self.assertEqual(row["counts"]["error"],10)
        self.assertEqual(len(row["evidence"]["error"]),3)
