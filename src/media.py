"""Optional local OCR and speech transcription for uploads and WhatsApp."""
import os
import subprocess
import wave
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from starlette.formparsers import MultiPartException, MultiPartParser, multipart

router = APIRouter()
MAX_BYTES = 20 * 1024 * 1024
MAX_SECONDS = 120
LANGS = "hin+eng+ben+tam+tel+mar+guj+kan+mal+pan+ori+urd"
TOO_LARGE = "Files must be 20 MB or smaller."


def enabled():
    return os.getenv("ENABLE_MEDIA") == "1"


@lru_cache(maxsize=1)
def whisper():
    from faster_whisper import WhisperModel

    return WhisperModel(os.getenv("WHISPER_MODEL") or "small", device="cpu", compute_type="int8")


def ocr(path):
    import pytesseract
    from PIL import Image

    try:
        with Image.open(path) as image:
            langs = os.getenv("OCR_LANGS") or LANGS
            return pytesseract.image_to_string(image, lang=langs, timeout=60).strip()
    except Image.DecompressionBombError:
        raise HTTPException(413, "Image dimensions are too large.") from None


def transcribe(path):
    # Decode one extra second to detect long recordings without trusting metadata.
    audio = path.with_suffix(".wav")
    subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file",
        "-i", str(path), "-map", "0:a:0", "-t", str(MAX_SECONDS + 1),
        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(audio),
    ], check=True, timeout=60, stderr=subprocess.DEVNULL)
    with wave.open(str(audio)) as wav:
        if wav.getnframes() > MAX_SECONDS * wav.getframerate():
            raise HTTPException(413, "Audio must be two minutes or shorter.")
    segments, _ = whisper().transcribe(str(audio))
    return " ".join(segment.text.strip() for segment in segments).strip()


def extract(data: bytes, content_type: str) -> str:
    if not enabled():
        raise HTTPException(404)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, TOO_LARGE)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "upload"
        path.write_bytes(data)
        try:
            if content_type.startswith("image/"):
                return ocr(path)
            if content_type.startswith(("audio/", "video/")):
                return transcribe(path)
            raise HTTPException(415, "Upload an image, an audio file or a video.")
        except (ImportError, FileNotFoundError):
            raise HTTPException(503, "Media tools are unavailable.") from None
        except (OSError, subprocess.SubprocessError, wave.Error, RuntimeError, ValueError):
            raise HTTPException(422, "Could not extract text from this file.") from None


@router.get("/api/config")
def config():
    return {"media": enabled()}


@router.post("/api/extract")
async def upload(request: Request):
    if not enabled():
        raise HTTPException(404)
    # Allow multipart framing, then check the file itself in extract().
    limit = MAX_BYTES + 65536
    length = int(request.headers.get("content-length", 0))
    if length > limit or (multipart is None and length > MAX_BYTES):
        raise HTTPException(413, TOO_LARGE)
    if multipart is None:
        raise HTTPException(503, "Media tools are unavailable.")
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise HTTPException(422, "Choose a file.")

    async def bounded_stream():
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                raise MultiPartException(TOO_LARGE)
            yield chunk

    parser = MultiPartParser(request.headers, bounded_stream(), max_files=1, max_fields=0)
    parser.spool_max_size = limit  # Only extract() writes media to disk.
    try:
        form = await parser.parse()
    except MultiPartException as exc:
        raise HTTPException(413 if exc.message == TOO_LARGE else 422, exc.message) from None
    except ValueError:
        raise HTTPException(422, "Invalid multipart upload.") from None
    try:
        file = form.get("file")
        if not file:
            raise HTTPException(422, "Choose a file.")
        data = await file.read(MAX_BYTES + 1)
        return {"text": await run_in_threadpool(extract, data, file.content_type or "")}
    finally:
        await form.close()
