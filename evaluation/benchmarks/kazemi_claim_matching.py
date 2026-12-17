"""Run from the repo root with python -m evaluation.benchmarks.kazemi_claim_matching."""
import csv
from collections import defaultdict

import numpy as np
from rank_bm25 import BM25Okapi

from evaluation import kazemi
from evaluation.bm25 import tokenize

from ._shared import (
    METHODS,
    RESAMPLES,
    SEED,
    Pool,
    bootstrap_means,
    interval,
    rank_metrics,
    save,
    table,
    wilson,
)

COSINE_CUTOFF = 0.907  # The published local calibration, independent of current app settings.


def read_pairs(path):
    # Match kazemi.sample's merge, but retain the first row's orientation and source IDs.
    prior = {(lang, a, b) for a, b, lang, _, _ in kazemi.sample(path)}
    labels, first, corpora = defaultdict(set), {}, defaultdict(set)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for idx, r in enumerate(csv.DictReader(stream)):
            lang = r["language"]
            a, b = r["text1"].strip(), r["text2"].strip()
            key = (lang, *sorted((a, b)))
            labels[key].add(r["majority_label"])
            first.setdefault(key, (idx, a, b, r["source1"], r["source2"]))
            corpora[lang].update(t for t in (a, b) if t)
    texts = sorted(set.union(*corpora.values()))
    ids = {text: i for i, text in enumerate(texts)}
    rows = []
    for key, votes in labels.items():
        idx, a, b, s1, s2 = first[key]
        if len(votes) != 1 or "No Majority" in votes or not a or not b:
            continue
        rows.append(dict(row_id=idx, language=key[0], label=next(iter(votes)),
                         split="calibration" if key in prior else "unseen",
                         text1_id=ids[a], text2_id=ids[b], source1=s1, source2=s2))
    if sum(r["split"] == "calibration" for r in rows) != len(prior) or len(prior) != 1200:
        raise ValueError("Could not reproduce the 1,200 prior pairs")
    return texts, rows, {lang: sorted(ids[t] for t in corpus) for lang, corpus in corpora.items()}


def score_pairs(rows, texts, corpora, vectors):
    words = [tokenize(t) for t in texts]
    for lang, ids in corpora.items():
        index = BM25Okapi([words[i] for i in ids])
        positions = {idx: pos for pos, idx in enumerate(ids)}
        for row in rows:
            if row["language"] != lang:
                continue
            a, b = row["text1_id"], row["text2_id"]
            row["cosine"] = float(np.einsum("i,i->", vectors[a], vectors[b]))
            ab = index.get_batch_scores(words[a], [positions[b]])[0]
            ba = index.get_batch_scores(words[b], [positions[a]])[0]
            row["bm25"] = (ab + ba) / 2
            left, right = set(words[a]), set(words[b])
            row["jaccard"] = len(left & right) / len(left | right)


def score_blocks(scores, positive):
    """Sweep distinct thresholds from high to low. Never split tied scores."""
    order = np.argsort(-scores, kind="stable")
    sorted_scores = scores[order]
    ends = np.flatnonzero(np.r_[sorted_scores[:-1] != sorted_scores[1:], True])
    tp = np.cumsum(positive[order])[ends]
    return sorted_scores[ends], tp, ends + 1 - tp


def auc_ap(scores, positive):
    _, tp, fp = score_blocks(scores, positive)
    # Each new positive beats all lower negatives and half the tied negatives.
    weights = np.diff(tp, prepend=0) / tp[-1]
    auc = weights @ (fp[-1] - fp + np.diff(fp, prepend=0) / 2) / fp[-1]
    ap = weights @ (tp / (tp + fp))
    return auc, ap


def score_intervals(scores, positive):
    rng = np.random.default_rng(SEED)
    samples = []
    while len(samples) < RESAMPLES:
        idx = rng.integers(len(scores), size=len(scores))
        y = positive[idx]
        if y.any() and not y.all():
            samples.append(auc_ap(scores[idx], y))
    limits = np.quantile(samples, [0.025, 0.975], axis=0)
    return [interval(v) for v in np.vstack([auc_ap(scores, positive), limits]).T]


def best_f1_cutoff(scores, positive):
    thresholds, tp, fp = score_blocks(scores, positive)
    f1 = 2 * tp / (tp + fp + positive.sum())
    return thresholds[np.argmax(f1)]  # Highest threshold wins an exact tie.


def decisions(predicted, positive):
    tp = (predicted & positive).sum()
    accuracy = wilson((predicted == positive).sum(), len(positive))
    precision = wilson(tp, predicted.sum())
    recall = wilson(tp, positive.sum())
    # Wilson indirect for F1 (Lam et al.): transform the Jaccard score interval.
    j = wilson(tp, (predicted | positive).sum())
    return [interval(v) for v in (accuracy, precision, recall, 2 * j / (1 + j))]


def retrieve(rows, texts, pool):
    targets = defaultdict(list)
    for row in rows:
        if row["label"] == "Very Similar":
            a, b = row["text1_id"], row["text2_id"]
            targets[a].append((b, row, "forward"))
            targets[b].append((a, row, "reverse"))
    rng = np.random.default_rng(SEED)
    for query in sorted(targets):
        hits = pool.search(texts[query], pool.vectors[query], rng, exclude=query)
        for gold, row, direction in targets[query]:
            for field, value in pool.result(hits, gold).items():
                row[f"{direction}_{field}"] = value


def summarize(rows, cutoff):
    languages = np.array([r["language"] for r in rows])
    positive = np.array([r["label"] == "Very Similar" for r in rows])
    unseen = np.array([r["split"] == "unseen" for r in rows])
    scores, decisions_table, retrieval, directions = [], [], [], []
    for code, language in [("", "All"), *kazemi.LANGUAGES.items()]:
        mask = languages == code if code else np.ones(len(rows), dtype=bool)
        group = [language, mask.sum(), positive[mask].sum()]
        for key, method in [("cosine", "Param 2"), ("bm25", "BM25"), ("jaccard", "Jaccard")]:
            values = np.array([r[key] for r in rows])[mask]
            scores.append([*group, method, *score_intervals(values, positive[mask])])

        test = mask & unseen
        positives = [r for r, keep in zip(rows, mask & positive) if keep]
        by_method = {}
        for key, method in METHODS.items():
            pred = np.array([r[key + "_pred"] for r, keep in zip(rows, test) if keep], dtype=bool)
            decisions_table.append([language, test.sum(), positive[test].sum(), method,
                                    pred.sum(), *decisions(pred, positive[test])])
            # One bootstrap unit per pair, including both query directions.
            metrics = []
            for direction in ("forward", "reverse"):
                values = rank_metrics([r[f"{direction}_{key}_rank"] for r in positives])
                metrics.append(values)
                directions.append([language, direction, len(positives), method,
                                   *map(interval, bootstrap_means(values))])
            by_method[key] = np.mean(metrics, axis=0)
            retrieval.append([language, 2 * len(positives), method,
                              *map(interval, bootstrap_means(by_method[key]))])
        if not code:
            difference = by_method["param2"] - by_method["bm25"]
            retrieval.append([language, 2 * len(positives), "Param 2 − BM25",
                              *map(interval, bootstrap_means(difference))])
    metrics = ["Method", "R@1", "R@5", "MRR"]
    return {
        "kazemi-scores": table(["Language", "Pairs", "Positive", "Method", "ROC-AUC", "AP"], scores),
        "kazemi-cutoff": (
            f"Param 2 used cosine ≥ {COSINE_CUTOFF}. BM25 used score ≥ {float(cutoff)!r}.\n\n"
            + table(["Language", "Pairs", "Positive", "Method", "Predicted positive",
                     "Accuracy", "Precision", "Recall", "F1"], decisions_table)
        ),
        "kazemi-retrieval": table(["Language", "Queries", *metrics], retrieval),
        "kazemi-directions": table(["Language", "Direction", "Queries", *metrics], directions),
    }


def main():
    texts, rows, corpora = read_pairs(kazemi.CACHE / kazemi.NAME)
    pool = Pool(texts)
    score_pairs(rows, texts, corpora, pool.vectors)
    prior = [r for r in rows if r["split"] == "calibration"]
    cutoff = best_f1_cutoff(np.array([r["bm25"] for r in prior]),
                            np.array([r["label"] == "Very Similar" for r in prior]))
    for row in rows:
        if row["split"] == "unseen":
            row["param2_pred"] = int(row["cosine"] >= COSINE_CUTOFF)
            row["bm25_pred"] = int(row["bm25"] >= cutoff)
    retrieve(rows, texts, pool)
    sections = summarize(rows, cutoff)
    save(__file__, rows, sections)
    for section in sections.values():
        print("\n".join(line for line in section.splitlines() if line.startswith("| All ")))


if __name__ == "__main__":
    main()
