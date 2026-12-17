"""Run python -m src.index after updating data/factchecks.jsonl."""
import json
import os
import sys
from pathlib import Path

import numpy as np
from bs4 import BeautifulSoup

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.clean import clean
from src.embed import ROOT, embed
from src.vectorstore import NumpyStore, QdrantStore

DATA = Path(os.getenv("POLYFACT_DATA_DIR") or ROOT / "data")


def corpus():
    return [json.loads(line) for line in (DATA / "factchecks.jsonl").read_text(encoding="utf-8").splitlines()]


def documents(rows):
    texts = []
    for row in rows:
        title = row["title"]
        texts.extend([title, (title + " " + row["excerpt"]).strip()])
    return texts


def build():
    rows = corpus()
    vectors = embed(documents(rows)).reshape(len(rows), 2, -1)
    np.savez(DATA / "index.npz", ids=[row["id"] for row in rows], vectors=vectors)
    print(f"Indexed {len(rows)} fact-checks, matrix {vectors.shape}")
    # Warm the demo cache from the example buttons shown on the page.
    page = BeautifulSoup((ROOT / "src/static/index.html").read_text(encoding="utf-8"), "lxml")
    embed([clean(button["data-text"]) for button in page.select("button[data-text]")])


class Index:
    def __init__(self, *, local=False):
        self.rows = corpus()
        with np.load(DATA / "index.npz") as index:
            if index["ids"].tolist() != [row["id"] for row in self.rows]:
                raise ValueError("Corpus changed. Rebuild with python -m src.index")
            url = None if local else os.getenv("QDRANT_URL")
            self.store = QdrantStore(url) if url else NumpyStore(index["vectors"])

    @property
    def vectors(self):
        return self.store.vectors

    @vectors.setter
    def vectors(self, vectors):
        self.store = NumpyStore(vectors)

    def ready(self):
        return bool(self.rows and self.store and self.store.ready(len(self.rows)))

    def search(self, queries: list[str], k=5):
        cleaned = [clean(q) for q in queries]
        valid = [i for i, q in enumerate(cleaned) if q]
        results = [[] for _ in queries]
        for i, vector in zip(valid, embed([cleaned[i] for i in valid], fast=True)):
            results[i] = self.store.search(vector, k)
        return results


if __name__ == "__main__":
    build()
