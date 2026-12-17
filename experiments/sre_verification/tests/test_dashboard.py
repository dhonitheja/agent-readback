import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
from fastapi.testclient import TestClient
import dashboard

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(dashboard.app,base_url="http://127.0.0.1:8766")
    def test_host_denied(self):
        self.assertEqual(self.client.get("/",headers={"host":"evil.example"}).status_code,403)
    def test_origin_denied(self):
        self.assertEqual(self.client.post("/api/cases/1/run").status_code,403)
    def test_invalid_case(self):
        self.assertEqual(self.client.get("/api/cases/4/review").status_code,404)
    def test_status(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(dashboard,"DATA",Path(tmp)):
            r=self.client.get("/api/status")
            self.assertEqual(r.status_code,200)
            self.assertFalse(r.json()["external_models_enabled"])
            self.assertEqual(r.json()["reserved_microdollars"],0)
            self.assertEqual(r.headers["cache-control"],"no-store")
