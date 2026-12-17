"""Offline HTTP tests against a three-row index built with the fake embedder."""
import hashlib
import json
import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient

with patch.dict(os.environ, POLYFACT_FAKE_EMBED="1", SENTRY_DSN="", QDRANT_URL=""):
    from src import app, feedback, index, ops
    from src.embed import BudgetExceeded

TITLE = "Schools will close on Monday"


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch.dict(os.environ, POLYFACT_FAKE_EMBED="1", QDRANT_URL="", REDIS_URL="",
                                         RATE_PER_MINUTE="", RATE_PER_DAY="", TRUST_PROXY=""))
        data = Path(cls.enterClassContext(TemporaryDirectory()))
        rows = [
            dict(id="a", title="New rail fares", excerpt="Ticket prices", lang="en"),
            dict(id="b", title=TITLE, excerpt="The school calendar", lang="en"),
            dict(id="c", title="बैंक की छुट्टी", excerpt="बैंक बंद", lang="hi"),
        ]
        (data / "factchecks.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        with patch.object(index, "DATA", data), patch("builtins.print"):
            index.build()
            cls.enterClassContext(patch.object(app, "engine", index.Index()))
        cls.client = cls.enterClassContext(TestClient(app.app))

    def setUp(self):
        self.enterContext(patch.dict(ops._counters, clear=True))
        self.logs = self.enterContext(self.assertLogs(app.logger))

    def post(self, query=TITLE, **kwargs):
        return self.client.post("/api/match", json={"query": query}, **kwargs)

    def test_exact_title_and_private_request_log(self):
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["band"], "Fact-check found")
        self.assertEqual(response.json()["results"][0]["id"], "b")
        record, = self.logs.records
        line = record.getMessage()
        self.assertNotIn(TITLE, line)
        self.assertNotIn("testclient", line)
        entry = json.loads(line)
        self.assertEqual(entry["request_id"], response.headers["X-Request-ID"])
        self.assertEqual(UUID(entry["request_id"]).version, 4)
        self.assertRegex(entry["ip_hash"], "^[0-9a-f]{16}$")
        self.assertIn("ts", entry)
        self.assertGreaterEqual(entry["latency_ms"], 0)
        self.assertEqual((entry["method"], entry["path"], entry["status"]), ("POST", "/api/match", 200))
        self.assertEqual((entry["top_score"], entry["band"], entry["lang"]), (1, "Fact-check found", "en"))

    def test_invalid_queries(self):
        for query in ("", "🛑 !!!", "$%#"):
            self.assertEqual(self.post(query).status_code, 422)

    def test_feedback_requires_consent_to_save_text(self):
        query = f"Forwarded: {TITLE} https://example.org"
        body = dict(query=query, factcheck_id="b", score=0.9, band="Fact-check found", label="right")
        path = Path(self.enterContext(TemporaryDirectory())) / "feedback.sqlite"
        with patch.object(feedback, "DB", path):
            for change in [dict(label="bad"), dict(factcheck_id="missing"), dict(share="true")]:
                self.assertEqual(self.client.post("/api/feedback", json=body | change).status_code, 422)
            self.assertFalse(path.exists())
            for change in [{}, dict(share=False), dict(share=True, label="wrong")]:
                self.assertEqual(self.client.post("/api/feedback", json=body | change).status_code, 200)
            self.assertEqual(len(feedback.shared_labels()), 1)
            with closing(sqlite3.connect(path)) as db:
                rows = db.execute("SELECT query_hash, query, label FROM feedback ORDER BY rowid").fetchall()
        digest = hashlib.sha256(TITLE.encode()).hexdigest()
        self.assertEqual(rows, [(digest, None, "right"), (digest, None, "right"), (digest, query, "wrong")])
        self.assertNotIn(TITLE, str(self.logs.output))

    @patch.dict(os.environ, RATE_PER_MINUTE="1")
    def test_feedback_shares_search_limit(self):
        self.assertEqual(self.post().status_code, 200)
        response = self.client.post("/api/feedback", json={})
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response.headers)

    def test_unavailable_and_budget(self):
        with patch("src.index.embed", side_effect=RuntimeError(TITLE)):
            self.assertEqual(self.post().status_code, 503)
        with patch("src.index.embed", side_effect=BudgetExceeded):
            response = self.post()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Daily search budget reached. Try again tomorrow.")
        self.assertNotIn(TITLE, str(self.logs.output))

    @patch("src.ops.time")
    def test_twenty_first_request_and_minute_reset(self, clock):
        clock.time.return_value = 125
        for _ in range(20):
            self.assertEqual(self.post().status_code, 200)
        response = self.post()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "55")
        self.assertIn("X-Request-ID", response.headers)
        clock.time.return_value = 180
        self.assertEqual(self.post().status_code, 200)

    @patch.dict(os.environ, RATE_PER_DAY="1")
    @patch("src.ops.time")
    def test_daily_limit_and_salt_rotate_at_utc_midnight(self, clock):
        clock.time.return_value = 86300
        self.assertEqual(self.post().status_code, 200)
        clock.time.return_value = 86399
        response = self.post()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "1")
        clock.time.return_value = 86400
        self.assertEqual(self.post().status_code, 200)
        first, second, third = [json.loads(r.getMessage())["ip_hash"] for r in self.logs.records]
        self.assertEqual(first, second)
        self.assertNotEqual(first, third)

    @patch.dict(os.environ, RATE_PER_DAY="1")
    @patch("src.ops.time")
    def test_forwarded_ip_requires_trusted_proxy(self, clock):
        clock.time.return_value = 100

        def post(forwarded):
            return self.post(headers={"X-Forwarded-For": forwarded}).status_code

        self.assertEqual(post("192.0.2.1"), 200)
        self.assertEqual(post("192.0.2.2"), 429)
        with patch.dict(os.environ, TRUST_PROXY="1"):
            self.assertEqual(post("192.0.2.1, 192.0.2.2"), 200)
            self.assertEqual(post("192.0.2.1"), 429)
            self.assertEqual(post("192.0.2.2"), 200)

    def test_health_and_readiness(self):
        self.assertEqual(self.client.get("/readyz").status_code, 200)
        with patch.object(app.engine, "store", None):
            self.assertEqual(self.client.get("/readyz").status_code, 503)
        with patch.object(app, "engine", None):
            self.assertEqual(self.client.get("/readyz").status_code, 503)
            response = self.client.get("/healthz")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"status": "ok"})


class SentryTests(unittest.TestCase):
    def test_strips_request_contents(self):
        event = {"request": dict(method="POST", data={"query": TITLE}, body=TITLE, query_string=TITLE)}
        self.assertEqual(app.strip_request(event, {}), {"request": {"method": "POST"}})
