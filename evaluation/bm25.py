"""Lexical baseline. Raw BM25 scores and cosine scores have different scales."""

import unicodedata

import numpy as np
from rank_bm25 import BM25Okapi


def tokenize(text):
    # Python's \w splits Hindi words at combining marks such as vowel signs.
    text = unicodedata.normalize("NFC", text).lower()
    return "".join(
        c if c.isalnum() or c == "_" or unicodedata.category(c).startswith("M") else " "
        for c in text
    ).split()


class BM25:
    def __init__(self, rows):
        self.index = BM25Okapi([tokenize(r["title"] + " " + r["excerpt"]) for r in rows])

    def search(self, query):
        words = tokenize(query)
        scores = self.index.get_scores(words)
        hits = [(int(i), float(scores[i])) for i in np.argsort(-scores, kind="stable") if scores[i] > 0]
        if not hits:
            return [], "No fact-check found"

        # Use a fixed lexical heuristic, independent of the evaluation labels.
        top, score = hits[0]
        terms = set(words)
        matched = terms.intersection(self.index.doc_freqs[top])
        overlap = len(matched) / len(terms)
        runner_up = hits[1][1] if len(hits) > 1 else 0
        if len(matched) >= 2 and overlap >= 0.8 and runner_up <= 0.9 * score:
            return hits, "Fact-check found"
        return hits, "Possibly related" if overlap >= 0.5 else "No fact-check found"
