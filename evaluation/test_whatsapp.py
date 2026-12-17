"""Offline webhook checks using synthetic, signed Meta events."""
import hmac
import json
import os
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

with patch.dict(os.environ, POLYFACT_FAKE_EMBED="1", SENTRY_DSN="", QDRANT_URL=""):
    from src import app, ops, whatsapp

PATH = "/whatsapp/webhook"
SENDER = "919876543210"
QUERY = "Schools will close on Monday"
TEXT = {"id": "wamid.1", "from": SENDER, "type": "text", "text": {"body": QUERY}}


class WhatsAppTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, WHATSAPP_APP_SECRET="secret", WHATSAPP_TOKEN="bearer",
                                     WHATSAPP_PHONE_NUMBER_ID="123", WHATSAPP_VERIFY_TOKEN="verify",
                                     WHATSAPP_GRAPH_VERSION="", ENABLE_MEDIA="", REDIS_URL="",
                                     RATE_PER_MINUTE="", RATE_PER_DAY="", POLYFACT_FAKE_EMBED="1"))
        self.enterContext(patch.dict(ops._counters, clear=True))
        self.get = self.enterContext(patch("src.whatsapp.requests.get"))
        self.post = self.enterContext(patch("src.whatsapp.requests.post"))
        engine = Mock()
        engine.rows = [dict(title=QUERY, verdict="False", source="News", date="2026-04-12",
                            url="https://example.org/article")]
        engine.search.return_value = [[(0, 1.0)]]
        self.engine = self.enterContext(patch.object(app, "engine", engine))
        self.logs = self.enterContext(self.assertLogs(app.logger))
        self.client = self.enterContext(TestClient(app.app))

    def send(self, *messages, secret=b"secret"):
        data = {"entry": [{"changes": [{"value": {"messages": messages}}]}]}
        body = json.dumps(data, indent=2).encode()
        signature = "sha256=" + hmac.new(secret, body, "sha256").hexdigest()
        return self.client.post(PATH, content=body, headers={"X-Hub-Signature-256": signature})

    def test_handshake(self):
        params = {"hub.mode": "subscribe", "hub.verify_token": "verify", "hub.challenge": "007"}
        response = self.client.get(PATH, params=params)
        self.assertEqual((response.status_code, response.text), (200, "007"))
        self.assertIn("text/plain", response.headers["content-type"])
        for key in ("hub.mode", "hub.verify_token"):
            self.assertEqual(self.client.get(PATH, params={**params, key: "wrong"}).status_code, 403)
        self.assertNotIn("verify", str(self.logs.output))

    @patch.dict(os.environ, WHATSAPP_TOKEN="")
    def test_disabled(self):
        self.assertEqual(self.client.get(PATH).status_code, 404)
        self.assertEqual(self.send(TEXT).status_code, 404)
        self.post.assert_not_called()

    def test_bad_signature(self):
        self.assertEqual(self.send(TEXT, secret=b"other").status_code, 403)
        self.assertEqual(self.client.post(PATH).status_code, 403)
        self.engine.search.assert_not_called()
        self.post.assert_not_called()

    def test_signed_reply_and_retry(self):
        for _ in range(2):
            self.assertEqual(self.send(TEXT).status_code, 200)
        self.engine.search.assert_called_once_with([QUERY])
        self.post.assert_called_once_with(
            "https://graph.facebook.com/v21.0/123/messages", headers={"Authorization": "Bearer bearer"},
            json={"messaging_product": "whatsapp", "to": SENDER, "type": "text",
                  "text": {"preview_url": False, "body": f"Fact-check found\n• False — {QUERY}\n"
                           "News, 2026-04-12\nhttps://example.org/article"}},
            timeout=10, allow_redirects=False,
        )
        for value in (SENDER, QUERY):
            self.assertNotIn(value, str(self.logs.output))
            self.assertNotIn(value, str(ops._counters))

    @patch.dict(os.environ, RATE_PER_MINUTE="1")
    def test_sender_limit_and_no_results(self):
        self.engine.search.return_value = [[]]
        self.send(TEXT, dict(TEXT, id="second"), {**TEXT, "id": "third", "from": "919999999999"})
        self.assertEqual(self.engine.search.call_count, 2)
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual(self.post.call_args.kwargs["json"]["text"]["body"], "No fact-check found")

    def test_send_failure_is_private_and_does_not_stop_batch(self):
        self.post.side_effect = [RuntimeError(f"{SENDER} {QUERY}"), Mock()]
        with self.assertLogs(whatsapp.logger) as logs:
            self.assertEqual(self.send(TEXT, dict(TEXT, id="second")).status_code, 200)
        self.assertEqual(self.post.call_count, 2)
        self.assertNotIn(SENDER, str(logs.output))
        self.assertNotIn(QUERY, str(logs.output))

    def test_media_off(self):
        self.send(dict(TEXT, type="audio", audio={"id": "123"}))
        self.get.assert_not_called()
        self.engine.search.assert_not_called()
        self.assertEqual(self.post.call_args.kwargs["json"]["text"]["body"], whatsapp.PASTE_TEXT)

    @patch.dict(os.environ, ENABLE_MEDIA="1")
    @patch("src.whatsapp.media.extract", return_value=QUERY)
    def test_media_download(self, extract):
        url = "https://lookaside.fbsbx.com/attachment"
        self.get.return_value.json.return_value = {"url": url, "mime_type": "audio/ogg"}
        self.get.return_value.__enter__.return_value.iter_content.return_value = [b"o", b"gg"]
        self.send(dict(TEXT, type="audio", audio={"id": "321"}))
        self.assertEqual([call.args[0] for call in self.get.call_args_list],
                         ["https://graph.facebook.com/v21.0/321", url])
        extract.assert_called_once_with(b"ogg", "audio/ogg")
        self.engine.search.assert_called_once_with([QUERY])
        self.post.assert_called_once()

    @patch.dict(os.environ, ENABLE_MEDIA="1")
    @patch("src.whatsapp.media.MAX_BYTES", 2)
    @patch("src.whatsapp.media.extract")
    def test_download_limit(self, extract):
        self.get.return_value.json.return_value = {"url": "https://lookaside.fbsbx.com/a",
                                                   "mime_type": "image/jpeg"}
        self.get.return_value.__enter__.return_value.iter_content.return_value = [b"a", b"bc"]
        self.send(dict(TEXT, type="image", image={"id": "123"}))
        extract.assert_not_called()
        self.engine.search.assert_not_called()
        self.assertEqual(self.post.call_args.kwargs["json"]["text"]["body"], whatsapp.PASTE_TEXT)

    @patch("src.ops.time")
    def test_dedupe_expires_after_first_delivery(self, clock):
        for now in (1, 86400, 86401):
            clock.time.return_value = now
            self.send(TEXT)
        self.assertEqual(self.post.call_count, 2)
