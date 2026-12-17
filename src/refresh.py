"""Update the corpus and both vectors for each new or renamed check. Run python -m src.refresh."""
import hashlib
import json
import os
import sys
from contextlib import ExitStack, closing
from datetime import UTC, date, datetime, timedelta
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import numpy as np
import requests

from src import embed, index, scrape
from src.vectorstore import QdrantStore

GOOGLE_URL = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
LANGUAGES = "hi en bn ta te mr gu kn ml pa or as ur".split()
PUBLISHERS = ("newschecker.in", "boomlive.in", "factcrescendo.com", "vishvasnews.com", "factly.in", "pib.gov.in")


def normalize_url(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return ""
    return parts._replace(netloc=parts.netloc.lower(), path=parts.path.rstrip("/"),
                          query="", fragment="").geturl()


def google_rows(key, lang, max_age, site=None):
    # claims.search requires a query or publisher. Fall back to known publishers
    # if the service does not support a broad search for this language.
    search = {"reviewPublisherSiteFilter": site} if site else {"query": "*"}
    params = dict(languageCode=lang, maxAgeDays=max_age, pageSize=100, **search)
    while True:
        response = requests.get(GOOGLE_URL, headers={"X-Goog-Api-Key": key}, params=params,
                                timeout=35, allow_redirects=False)
        broad = not site and "pageToken" not in params
        if broad and response.status_code == 400:
            page = {}
        else:
            response.raise_for_status()
            page = response.json()
        if broad and not page.get("claims") and not page.get("nextPageToken"):
            for publisher in PUBLISHERS:
                yield from google_rows(key, lang, max_age, publisher)
            return
        for claim in page.get("claims", []):
            reviews = claim.get("claimReview")
            if not reviews or not (url := reviews[0].get("url")):
                continue
            review = reviews[0]
            text = claim.get("text", "")
            yield dict(id="gfc-" + hashlib.sha1(url.encode()).hexdigest()[:12],
                       source=review.get("publisher", {}).get("name", ""), lang=lang,
                       title=review.get("title") or text, excerpt=text, verdict=review.get("textualRating", ""),
                       date=review.get("reviewDate", "")[:10], url=url)
        if not (token := page.get("nextPageToken")):
            break
        params = dict(params, pageToken=token)


def sources(since):
    yield from scrape.sources(include_original=True, since=since.isoformat())
    if key := os.getenv("GOOGLE_FACTCHECK_API_KEY"):
        max_age = max(1, (datetime.now(UTC).date() - since).days)
        for lang in LANGUAGES:
            yield f"Google {lang}", google_rows(key, lang, max_age), None


def collect(rows, report):
    since = max(date.fromisoformat(row["date"]) for row in rows) - timedelta(days=3)
    limit = int(os.getenv("REFRESH_MAX_NEW") or 500)
    original = len(rows)
    urls = {normalize_url(row["url"]): i for i, row in enumerate(rows)}
    ids = {row["id"]: i for i, row in enumerate(rows)}
    changed = set()
    for name, stream, count in sources(since):
        stats = report[name] = dict(found=0, new=0, updated=0, failed=0)
        try:
            for row in islice(stream, count):
                try:
                    published = date.fromisoformat(row.get("date") or "")
                except (TypeError, ValueError):
                    stats["failed"] += 1
                    continue
                if published <= since or not row["title"]:
                    continue
                url = normalize_url(row["url"])
                if not url:
                    continue
                stats["found"] += 1
                # Remember aliases from overlapping feeds even if the title is unchanged.
                i = urls.get(url, ids.get(row["id"], len(rows)))
                urls[url] = i
                ids.setdefault(row["id"], i)
                if i == len(rows):
                    rows.append(row)
                    stats["new"] += 1
                    if len(rows) - original > limit:
                        sys.exit(f"More than REFRESH_MAX_NEW={limit} new checks. Data files unchanged.")
                else:
                    if i in changed or row["id"].startswith("gfc-") or row["title"] == rows[i]["title"]:
                        continue
                    # A publisher may change its ID. Keep the original ID for the index and feedback.
                    rows[i] = dict(row, id=rows[i]["id"])
                    stats["updated"] += 1
                changed.add(i)
        except (requests.RequestException, PermissionError, KeyError, ValueError, TypeError):
            stats["failed"] += 1
            print(f"Could not finish {name}", file=sys.stderr)
    return sorted(changed)


def publish(rows, vectors, positions, original):
    # Stage on the same filesystem. Keep links to both originals until all writes succeed.
    with TemporaryDirectory(dir=index.DATA) as directory, ExitStack() as rollback:
        stage = Path(directory)
        with (stage / "factchecks.jsonl").open("w", encoding="utf-8") as out:
            for row in rows:
                print(json.dumps(row, ensure_ascii=False), file=out)
        np.savez(stage / "index.npz", ids=[r["id"] for r in rows], vectors=vectors)
        for name in ("factchecks.jsonl", "index.npz"):
            target, backup = index.DATA / name, stage / ("old-" + name)
            os.link(target, backup)
            os.replace(stage / name, target)
            rollback.callback(os.replace, backup, target)
        if url := os.getenv("QDRANT_URL"):
            store = QdrantStore(url)
            with closing(store.client):
                if store.ready(original):
                    store.upsert(vectors[positions], positions)
                else:
                    store.migrate(vectors)
        rollback.pop_all()


def main():
    report = dict(ts=datetime.now(UTC).isoformat(), sources={}, ok=False)
    before = embed.tokens_used.get()
    try:
        current = index.Index(local=True)
        if not current.ready():
            sys.exit("Rebuild the local index before refresh.")
        rows = current.rows
        original = len(rows)
        positions = collect(rows, report["sources"])
        if positions:
            texts = index.documents(rows[i] for i in positions)
            vectors = np.empty((len(rows), 2, embed.DIM), dtype=np.float32)
            vectors[:original] = current.vectors
            vectors[positions] = embed.embed(texts).reshape(len(positions), 2, -1)
            publish(rows, vectors, positions, original)
        report["ok"] = True
    finally:
        report["tokens"] = embed.tokens_used.get() - before or None
        embed.CACHE.mkdir(exist_ok=True)
        with (embed.CACHE / "refresh.jsonl").open("a", encoding="utf-8") as log:
            print(json.dumps(report), file=log)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
