"""The only model client. Cache normalized vectors, never messages or credentials."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time

import numpy as np
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
MODEL = "param2-embedding"
ENDPOINT = "https://api-3cf4b59f.bharatgen.com/v1/embeddings"
CACHE = ROOT / ".cache"
DIM = 2048


def _request(session, texts):
    key = os.getenv("BHARATGEN_API_KEY")
    if not key:
        raise RuntimeError("Missing BHARATGEN_API_KEY for uncached text")
    headers = {"Authorization": f"Bearer {key}", "User-Agent": "polyfact/0.1"}
    for attempt in range(6):
        status, tokens, retry_after = 0, None, 0
        try:
            response = session.post(ENDPOINT, headers=headers, timeout=(10, 100),
                                    json={"model": MODEL, "input": texts}, allow_redirects=False)
            status = response.status_code
            if status == 200:
                payload = response.json()
                usage = payload.get("usage") or {}
                tokens = usage.get("total_tokens", usage.get("prompt_tokens"))
                data = sorted(payload["data"], key=lambda item: item.get("index", 0))
                matrix = np.asarray([item["embedding"] for item in data], dtype=np.float32)
                norms = np.linalg.norm(matrix, axis=1, keepdims=True)
                if (matrix.shape != (len(texts), DIM) or not np.isfinite(norms).all()
                        or (norms == 0).any()):
                    raise RuntimeError("Invalid Param 2 embeddings")
                return matrix / norms
            if status != 429 and status < 500:
                raise RuntimeError(f"Param 2 returned HTTP {status}")
            delay = response.headers.get("Retry-After", "")
            if delay.isdigit():
                retry_after = int(delay)
        except (requests.Timeout, requests.ConnectionError):
            pass
        except requests.RequestException:
            # A malformed header can make requests include the header value in its exception.
            raise RuntimeError("Embedding request failed") from None
        finally:
            with (CACHE / "usage.jsonl").open("a") as log:
                print(json.dumps(dict(status=status, inputs=len(texts), tokens=tokens)), file=log)
        if attempt < 5:
            time.sleep(max(2 ** attempt, retry_after))
    raise RuntimeError(f"Param 2 unavailable after retries (HTTP {status or 'network error'})")


def embed(texts: list[str]) -> np.ndarray:
    """Return L2-normalized rows in input order. A cache hit needs no API key."""
    CACHE.mkdir(exist_ok=True)
    keys = [hashlib.sha256((MODEL + text).encode()).digest() for text in texts]
    unique = dict(zip(keys, texts))
    vectors = {}
    with sqlite3.connect(CACHE / "emb.sqlite", timeout=600) as db, requests.Session() as session:
        db.execute("CREATE TABLE IF NOT EXISTS emb (key BLOB PRIMARY KEY, vector BLOB)")
        items = list(unique)
        for start in range(0, len(items), 32):
            # Serialize cache misses across simultaneous searches and index builds.
            db.execute("BEGIN IMMEDIATE")
            missing = []
            for key in items[start:start + 32]:
                hit = db.execute("SELECT vector FROM emb WHERE key=?", (key,)).fetchone()
                if hit:
                    vectors[key] = np.frombuffer(hit[0], dtype=np.float32)
                else:
                    missing.append(key)
            if missing:
                batch = _request(session, [unique[key] for key in missing])
                for key, vector in zip(missing, batch):
                    vectors[key] = vector
                    db.execute("INSERT INTO emb VALUES (?, ?)", (key, vector.tobytes()))
            db.commit()
    return np.asarray([vectors[k] for k in keys], dtype=np.float32).reshape(-1, DIM)
