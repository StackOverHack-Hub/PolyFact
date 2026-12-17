"""Offline media tests. Never load or download a Whisper model."""
import io
import os
import shutil
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

with patch.dict(os.environ, POLYFACT_FAKE_EMBED="1", SENTRY_DSN="", QDRANT_URL=""):
    from src import app, media


class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch.object(app.logger, "disabled", True))
        cls.client = cls.enterClassContext(TestClient(app.app))
        cls.enterClassContext(patch.dict(os.environ, ENABLE_MEDIA="1"))

    @patch.dict(os.environ, ENABLE_MEDIA="")
    def test_off_before_parsing(self):
        self.assertEqual(self.client.get("/api/config").json(), {"media": False})
        self.assertEqual(self.client.post("/api/extract").status_code, 404)

    def test_oversize(self):
        self.assertEqual(self.client.get("/api/config").json(), {"media": True})
        self.assertEqual(media.MAX_BYTES, 20 * 1024 * 1024)
        with patch.object(media, "MAX_BYTES", 1000):
            files = {"file": ("large.png", b"x" * 1001, "image/png")}
            self.assertEqual(self.client.post("/api/extract", files=files).status_code, 413)

    @unittest.skipUnless(media.multipart, "Install python-multipart to test form parsing")
    @patch.object(media, "extract", return_value="A sample claim")
    def test_upload(self, extract):
        files = {"file": ("image.png", b"sample", "image/png")}
        self.assertEqual(self.client.post("/api/extract", files=files).json(), {"text": "A sample claim"})
        extract.assert_called_once_with(b"sample", "image/png")
        for kind in ("text/plain", "multipart/form-data"):
            response = self.client.post("/api/extract", content=b"bad", headers={"Content-Type": kind})
            self.assertEqual(response.status_code, 422)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    @patch.object(media, "whisper")
    def test_speech_limit_and_cleanup(self, model):
        def recording(seconds):
            data = io.BytesIO()
            with wave.open(data, "wb") as wav:
                wav.setparams((1, 2, 8000, 0, "NONE", ""))
                wav.writeframes(b"\x00\x00" * 8000 * seconds)
            return data.getvalue()

        with self.assertRaises(HTTPException) as error:
            media.extract(recording(121), "audio/wav")
        self.assertEqual(error.exception.status_code, 413)
        model.assert_not_called()
        transcribe = model.return_value.transcribe
        transcribe.return_value = ([SimpleNamespace(text=" Hello")], None)
        self.assertEqual(media.extract(recording(120), "audio/wav"), "Hello")
        self.assertFalse(Path(transcribe.call_args.args[0]).parent.exists())

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract is not installed")
    @patch.dict(os.environ, OCR_LANGS="eng")
    def test_ocr(self):
        try:
            import pytesseract  # noqa: F401
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            self.skipTest("Install requirements-media.txt for OCR")
        image = Image.new("RGB", (600, 140), "white")
        ImageDraw.Draw(image).text((30, 30), "HELLO WORLD", fill="black", font=ImageFont.load_default(64))
        data = io.BytesIO()
        image.save(data, format="PNG")
        self.assertIn("HELLO", media.extract(data.getvalue(), "image/png"))
