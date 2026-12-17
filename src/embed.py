"""Param 2 client. Cache normalized vectors, never messages or credentials."""
import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing
from contextvars import ContextVar
from pathlib import Path

import numpy as np
import requests
from dotenv import load_dotenv

from src.ops import incr

ROOT = Path(__file__).resolve().parents[1]
if os.getenv("POLYFACT_FAKE_EMBED") != "1":
    load_dotenv(ROOT / ".env")
MODEL = "param2-embedding"
ENDPOINT = "https://api-3cf4b59f.bharatgen.com/v1/embeddings"
CACHE = ROOT / ".cache"
DIM = 2048
# Per-context usage lets a refresh report its own calls, even with shared Redis counters.
tokens_used = ContextVar("tokens_used", default=0)


class BudgetExceeded(RuntimeError):
    pass


def _tokens(amount=0):
    # UTC days start at multiples of 86400 seconds since the Unix epoch.
    return incr(f"polyfact:tokens:{int(time.time()) // 86400}", amount, 86400)


def _request(session, texts, fast=False):
    key = os.getenv("BHARATGEN_API_KEY")
    if not key:
        raise RuntimeError("Missing BHARATGEN_API_KEY for uncached text")
    headers = {"Authorization": f"Bearer {key}", "User-Agent": "polyfact/0.1"}
    timeout, attempts = ((5, 10), 2) if fast else ((10, 100), 6)
    budget = int(os.getenv("DAILY_TOKEN_BUDGET") or 0)
    for attempt in range(attempts):
        if budget and _tokens() >= budget:
            raise BudgetExceeded("Daily search budget reached. Try again tomorrow.")
        status, tokens, retry_after = 0, None, 0
        try:
            response = session.post(ENDPOINT, headers=headers, timeout=timeout,
                                    json={"model": MODEL, "input": texts}, allow_redirects=False)
            status = response.status_code
            if status == 200:
                payload = response.json()
                usage = payload.get("usage") or {}
                tokens = usage.get("total_tokens", usage.get("prompt_tokens"))
                if tokens:
                    tokens_used.set(tokens_used.get() + tokens)
                    _tokens(tokens)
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
        if fast and retry_after > 1:
            break
        if attempt + 1 < attempts:
            time.sleep(max(2 ** attempt, retry_after))
    raise RuntimeError(f"Param 2 unavailable after retries (HTTP {status or 'network error'})")


def _fake(texts):
    matrix = np.empty((len(texts), DIM), dtype=np.float32)
    for row, text in zip(matrix, texts):
        seed = int.from_bytes(hashlib.sha256(text.encode()).digest(), "big")
        row[:] = np.random.default_rng(seed).standard_normal(DIM, dtype=np.float32)
        row /= np.linalg.norm(row)
    return matrix


def _init_cache(db):
    # Concurrent first opens can return SQLITE_BUSY on the WAL switch even with a busy timeout.
    for attempt in range(5):
        try:
            db.execute("PRAGMA journal_mode=WAL")
            break
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY or attempt == 4:
                raise
            time.sleep(0.01)
    db.execute("CREATE TABLE IF NOT EXISTS emb (key BLOB PRIMARY KEY, vector BLOB)")


def embed(texts: list[str], fast=False) -> np.ndarray:
    """Return L2-normalized rows in input order. A cache hit needs no API key."""
    if os.getenv("POLYFACT_FAKE_EMBED") == "1":
        return _fake(texts)
    CACHE.mkdir(exist_ok=True)
    keys = [hashlib.sha256((MODEL + text).encode()).digest() for text in texts]
    unique = dict(zip(keys, texts))
    vectors = {}
    with closing(sqlite3.connect(CACHE / "emb.sqlite", timeout=10)) as db, requests.Session() as session:
        _init_cache(db)
        items = list(unique)
        for start in range(0, len(items), 32):
            missing = []
            for key in items[start:start + 32]:
                hit = db.execute("SELECT vector FROM emb WHERE key=?", (key,)).fetchone()
                if hit:
                    vectors[key] = np.frombuffer(hit[0], dtype=np.float32)
                else:
                    missing.append(key)
            if missing:
                batch = _request(session, [unique[key] for key in missing], fast=fast)
                # No write transaction during the request. Another worker may have filled the same key.
                with db:
                    for key, vector in zip(missing, batch):
                        vectors[key] = vector
                        db.execute("INSERT OR IGNORE INTO emb VALUES (?, ?)", (key, vector.tobytes()))
    return np.asarray([vectors[k] for k in keys], dtype=np.float32).reshape(-1, DIM)
