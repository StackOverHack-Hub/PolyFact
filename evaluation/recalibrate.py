"""Report candidate bands on opt-in feedback without changing the live thresholds."""
import sys
from collections import Counter
from itertools import groupby
from operator import itemgetter
from pathlib import Path

import numpy as np

from src import feedback, index

REPORT = Path(__file__).with_name("recalibration.md")


def split(labels):
    ordered = sorted(labels, key=itemgetter("ts"))
    middle = len(ordered) // 2
    return ordered[:middle], ordered[middle:]


def cutoffs(tune):
    scores = [r["score"] for r in tune if r["label"] == "right"]
    low = float(np.percentile(scores, 5)) if scores else None
    high = None
    right = total = 0
    # Include every tie before testing precision at this score.
    by_score = itemgetter("score")
    for score, group in groupby(sorted(tune, key=by_score, reverse=True), by_score):
        for row in group:
            total += 1
            right += row["label"] == "right"
        if right / total >= 0.9:
            high = score
    return high, low


def metrics(test, cutoff):
    if cutoff is None:
        return None, None
    hits = [r for r in test if r["score"] >= cutoff]
    correct = sum(r["label"] == "right" for r in hits)
    right = sum(r["label"] == "right" for r in test)
    return correct / len(hits) if hits else None, correct / right if right else None


def report(labels, languages):
    tune, test = split(labels)
    lines = [
        "# Recalibration from shared messages", "",
        f"Of {len(labels)} labels, {sum(r['label'] == 'right' for r in labels)} are right. "
        "The older half sets the cutoffs. The newer half measures precision and recall.", "",
        "HIGH is the lowest observed score with at least 90% precision. "
        "LOW is the fifth percentile of right scores. A dash means no cutoff or no denominator.", "",
        "| Fact-check language | Tune | Test | Band | Cutoff | Test precision | Test recall |",
        "|---|---:|---:|---|---:|---:|---:|",
    ]

    def add(name, older, newer):
        for band, cutoff in zip(("HIGH", "LOW"), cutoffs(older)):
            precision, recall = metrics(newer, cutoff)
            values = [f"{cutoff:.6g}" if cutoff is not None else "—",
                      *(f"{p:.1%}" if p is not None else "—" for p in (precision, recall))]
            lines.append(f"| {name} | {len(older)} | {len(newer)} | {band} | " + " | ".join(values) + " |")

    add("All", tune, test)
    counts = Counter(languages.get(r["factcheck_id"]) for r in labels)
    for lang in sorted(k for k, n in counts.items() if k and n >= 50):
        add(lang, [r for r in tune if languages.get(r["factcheck_id"]) == lang],
            [r for r in test if languages.get(r["factcheck_id"]) == lang])
    return "\n".join(lines) + "\n"


def main():
    labels = feedback.shared_labels()
    if len(labels) < 30:
        sys.exit(f"Need at least 30 labels with shared text. Found {len(labels)}.")
    text = report(labels, {r["id"]: r["lang"] for r in index.corpus()})
    REPORT.write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
