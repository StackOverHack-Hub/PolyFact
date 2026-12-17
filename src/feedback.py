"""Keep the submitted message only when the sender opts in."""
import hashlib
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

from src.clean import clean
from src.embed import CACHE

DB = CACHE / "feedback.sqlite"


def save(message):
    DB.parent.mkdir(exist_ok=True)
    digest = hashlib.sha256(clean(message.query).encode()).hexdigest()
    with closing(sqlite3.connect(DB, timeout=10)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS feedback (
            ts TEXT, query_hash TEXT, query TEXT, factcheck_id TEXT, score REAL, band TEXT, label TEXT
        )""")
        db.execute("INSERT INTO feedback VALUES (?, ?, ?, ?, ?, ?, ?)", (
            datetime.now(UTC).isoformat(), digest, message.query if message.share else None,
            message.factcheck_id, message.score, message.band, message.label,
        ))


def shared_labels():
    if not DB.exists():
        return []
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return db.execute("""SELECT ts, factcheck_id, score, label FROM feedback
                             WHERE query IS NOT NULL ORDER BY rowid""").fetchall()
