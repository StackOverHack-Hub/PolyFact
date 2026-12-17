"""Shared ranking, uncertainty estimates and output for the public benchmarks."""
import csv
from pathlib import Path
from statistics import NormalDist

import numpy as np
from rank_bm25 import BM25Okapi

from evaluation.bm25 import tokenize
from src.embed import CACHE, embed

HERE = Path(__file__).resolve().parent
SEED = 2026
RESAMPLES = 1000
EN, HI = "eng_Latn", "hin_Deva"
METHODS = {"param2": "Param 2", "bm25": "BM25"}


def read_in22():
    import pyarrow.parquet as pq

    data = pq.read_table(CACHE / "bench/in22.parquet").to_pydict()
    if len(data) != 23 or any(len(col) != 1024 or not all(col) for col in data.values()):
        raise ValueError("Expected the complete 23-column IN22-Gen test split")
    return data


def wilson(successes, total):
    if not total:
        return np.full(3, np.nan)
    z = NormalDist().inv_cdf(0.975)
    p = successes / total
    center = (p + z**2 / (2 * total)) / (1 + z**2 / total)
    half = z * np.sqrt(p * (1 - p) / total + z**2 / (4 * total**2)) / (1 + z**2 / total)
    return np.array([p, max(0, center - half), min(1, center + half)])


def interval(values, digits=3):
    point, low, high = values
    if np.isnan(point):
        return "—"
    return f"{point:.{digits}f} [{low:.{digits}f}, {high:.{digits}f}]"


def bootstrap_means(values):
    """Each row is a sampling unit. Resample it intact across all columns."""
    rng = np.random.default_rng(SEED)
    indices = rng.integers(len(values), size=(RESAMPLES, len(values)))
    draws = values[indices].mean(axis=1)
    return np.vstack([values.mean(axis=0), np.quantile(draws, [0.025, 0.975], axis=0)]).T


def rank_metrics(ranks):
    ranks = np.asarray(ranks)
    return np.stack([ranks == 1, ranks <= 5, 1 / ranks], axis=-1)


class Pool:
    """Cosine and Okapi BM25 over exactly the same candidate IDs."""

    def __init__(self, texts, ids=None):
        self.ids = np.arange(len(texts)) if ids is None else np.asarray(ids)
        self.positions = {idx: pos for pos, idx in enumerate(self.ids)}
        self.vectors = embed(texts)
        self.index = BM25Okapi([tokenize(text) for text in texts])

    def search(self, query, vector, rng, exclude=None):
        # A separate, label-independent permutation per query. Share it across methods.
        order = rng.permutation(len(self.ids))
        words = [w for w in tokenize(query) if w in self.index.idf]
        scores = {"param2": self.vectors @ vector, "bm25": self.index.get_scores(words)}
        rankings = {}
        for method, score in scores.items():
            if exclude is not None:
                score[self.positions[exclude]] = -np.inf
            ranked = order[np.argsort(-score[order], kind="stable")]
            rankings[method] = (score, ranked)
        return rankings

    def result(self, rankings, gold_id):
        result = {}
        gold = self.positions[gold_id]
        for name, (score, ranked) in rankings.items():
            result[name + "_rank"] = int(np.flatnonzero(ranked == gold)[0]) + 1
            result[name + "_top_id"] = self.ids[ranked[0]]
            result[name + "_top_score"] = float(score[ranked[0]])
            result[name + "_gold_score"] = float(score[gold])
            result[name + "_gold_ties"] = int(np.count_nonzero(score == score[gold]))
        return result


def bitext(source, target, queries, query_ids, gold_ids, pool, rng):
    rows = []
    for text, vector, idx, gold in zip(queries, embed(queries), query_ids, gold_ids, strict=True):
        row = dict(source=source, target=target, query_id=idx, gold_id=gold, pool_size=len(pool.ids))
        row.update(pool.result(pool.search(text, vector, rng), gold))
        rows.append(row)
    return rows


def table(header, rows):
    def line(cells):
        return "| " + " | ".join(map(str, cells)) + " |"

    return "\n".join([line(header), line(["---"] * len(header)), *map(line, rows)])


def save(module, rows, sections):
    """Update only this script's marked blocks. Keep the report prose and other tables."""
    path = HERE / (Path(module).stem + ".csv")
    with path.open("w", encoding="utf-8", newline="") as stream:
        fields = dict.fromkeys(key for row in rows for key in row)
        writer = csv.DictWriter(stream, fieldnames=list(fields), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report = HERE / "RESULTS.md"
    text = report.read_text(encoding="utf-8") if report.exists() else ""
    for name, body in sections.items():
        start, end = f"<!-- {name} -->", f"<!-- /{name} -->"
        if start not in text:
            text += f"\n{start}\n{end}\n"
        left, rest = text.split(start, 1)
        _, right = rest.split(end, 1)
        text = f"{left}{start}\n\n{body}\n\n{end}{right}"
    report.write_text(text, encoding="utf-8")
    print(f"Wrote {len(rows):,} rows to {path.name} and updated {report.name}")
