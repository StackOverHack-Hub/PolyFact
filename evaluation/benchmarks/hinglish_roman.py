"""Run from the repo root with python -m evaluation.benchmarks.hinglish_roman."""
import csv
import random

import numpy as np

from src.embed import CACHE

from ._shared import (
    EN,
    HI,
    METHODS,
    SEED,
    Pool,
    bitext,
    bootstrap_means,
    interval,
    rank_metrics,
    read_in22,
    save,
    table,
    wilson,
)


def main():
    data = read_in22()
    hindi_ids = {text: i for i, text in enumerate(data[HI])}
    if len(hindi_ids) != len(data[HI]):
        raise ValueError("Ambiguous Hindi alignment")
    with (CACHE / "bench/hinglish.csv").open(encoding="utf-8-sig", newline="") as stream:
        raw = list(csv.DictReader(stream))
    matched = [(i, r["Hinglish"], hindi_ids[r["Hindi"]])
               for i, r in enumerate(raw) if r["Hindi"] in hindi_ids]
    sampled = random.Random(SEED).sample(matched, 200)
    row_ids, queries, gold_ids = zip(*sampled)
    rng = np.random.default_rng(SEED)
    outputs, summary = [], []
    for target, language in [(HI, "Hindi"), (EN, "English")]:
        rows = bitext("Hinglish", target, queries, row_ids, gold_ids, Pool(data[target]), rng)
        outputs.extend(rows)
        for method, name in METHODS.items():
            metrics = rank_metrics([r[method + "_rank"] for r in rows])
            hits = metrics[:, :2].sum(axis=0)
            summary.append([language, name, int(hits[0]),
                            *[interval(wilson(n, len(rows))) for n in hits],
                            interval(bootstrap_means(metrics[:, 2:])[0])])
    report = (
        f"The file has {len(raw)} data rows and one header. "
        f"Exactly {len(matched)} Hindi strings matched. We dropped {len(raw) - len(matched)} rows "
        f"before sampling {len(sampled)} queries.\n\n"
        + table(["Target", "Method", "Top-1 hits", "@1", "R@5", "MRR"], summary)
    )
    save(__file__, outputs, {"hinglish": report})
    print(report)


if __name__ == "__main__":
    main()
