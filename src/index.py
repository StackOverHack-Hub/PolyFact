"""Run python -m src.index after updating data/factchecks.jsonl."""
import json
import sys
from pathlib import Path

import numpy as np
from bs4 import BeautifulSoup

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.clean import clean
from src.embed import ROOT, embed

DATA = ROOT / "data"


def corpus():
    return [json.loads(line) for line in (DATA / "factchecks.jsonl").read_text(encoding="utf-8").splitlines()]


def build():
    rows = corpus()
    texts = []
    for row in rows:
        title = row["title"]
        texts.extend([title, (title + " " + row["excerpt"]).strip()])
    vectors = embed(texts).reshape(len(rows), 2, -1)
    np.savez(DATA / "index.npz", ids=[row["id"] for row in rows], vectors=vectors)
    print(f"Indexed {len(rows)} fact-checks, matrix {vectors.shape}")
    # Warm the demo cache from the same five examples shown on the page.
    page = BeautifulSoup((ROOT / "src/static/index.html").read_text(encoding="utf-8"), "lxml")
    embed([clean(button["data-text"]) for button in page.select("button[data-text]")])


class Index:
    def __init__(self):
        self.rows = corpus()
        with np.load(DATA / "index.npz") as index:
            if index["ids"].tolist() != [row["id"] for row in self.rows]:
                raise ValueError("Corpus changed. Rebuild with python -m src.index")
            self.vectors = index["vectors"]

    def search(self, queries: list[str], k=5):
        cleaned = [clean(q) for q in queries]
        valid = [i for i, q in enumerate(cleaned) if q]
        results = [[] for _ in queries]
        matrix = self.vectors.reshape(2 * len(self.rows), -1)
        for i, vector in zip(valid, embed([cleaned[i] for i in valid])):
            scores = (matrix @ vector).reshape(-1, 2).max(axis=1).clip(-1, 1)
            ranking = np.argsort(-scores, kind="stable")[:k]
            results[i] = [(int(j), float(scores[j])) for j in ranking]
        return results


if __name__ == "__main__":
    build()
