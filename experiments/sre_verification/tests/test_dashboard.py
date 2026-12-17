import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
from fastapi.testclient import TestClient
import dashboard

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(dashboard.app,base_url="http://127.0.0.1:8766")
        self.client.cookies.set("readback_session",dashboard.SESSION_TOKEN)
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

    def test_unauthenticated(self):
        self.client.cookies.clear()
        for path in ("/api/status","/api/cases/1/report/json","/dashboard.js"):
            self.assertEqual(self.client.get(path).status_code,401)
    def test_login(self):
        self.client.cookies.clear()
        headers={"origin":"http://127.0.0.1:8766"}
        r=self.client.post("/login",data={"token":"wrong"},headers=headers)
        self.assertEqual(r.status_code,401)
        r=self.client.post("/login",data={"token":dashboard.SESSION_TOKEN},headers=headers,follow_redirects=False)
        self.assertEqual(r.status_code,303)
        self.assertIn("HttpOnly",r.headers["set-cookie"])
        self.assertEqual(self.client.get("/api/status").status_code,200)
    def test_csp_on_denial(self):
        r=self.client.get("/",headers={"host":"evil.example"})
        self.assertIn("script-src 'self'",r.headers["content-security-policy"])
    def test_concurrent_run(self):
        dashboard.RUN_LOCK.acquire()
        try:
            r=self.client.post("/api/cases/1/run",headers={"origin":"http://127.0.0.1:8766"})
            self.assertEqual(r.status_code,409)
        finally:
            dashboard.RUN_LOCK.release()

    def test_login_origin_policy(self):
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/").headers["referrer-policy"],"same-origin")
        for origin in ("null","https://evil.example"):
            r=self.client.post("/login",data={"token":dashboard.SESSION_TOKEN},headers={"origin":origin})
            self.assertEqual(r.status_code,403)
