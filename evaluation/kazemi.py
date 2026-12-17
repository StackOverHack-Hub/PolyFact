"""Calibrate on the Kazemi et al. (2021) claim matching pairs. Run with python -m evaluation.kazemi."""
import csv
import hashlib
import json
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))
from src.embed import embed

CACHE = ROOT / ".cache/kazemi"
RECORD = "https://zenodo.org/api/records/4890950"
NAME = "claim_matching_dataset.csv"
LANGUAGES = {"bn": "Bengali", "en": "English", "hi": "Hindi", "ml": "Malayalam", "ta": "Tamil"}


def fetch(url):
    for attempt in range(4):
        time.sleep(1.5 * 2**attempt)
        try:
            response = requests.get(url, timeout=(10, 90), headers={"User-Agent": "PolyFact/0.1"})
        except (requests.ConnectionError, requests.Timeout):
            if attempt == 3:
                raise
            continue
        if response.status_code == 429 or response.status_code >= 500:
            delay = response.headers.get("Retry-After", "")
            if delay.isdigit():
                time.sleep(int(delay))
            continue
        response.raise_for_status()
        return response.content
    raise RuntimeError("Zenodo is unavailable. Retry later.")


def download():
    CACHE.mkdir(parents=True, exist_ok=True)
    record_file = CACHE / "record.json"
    if not record_file.exists():
        record = json.loads(fetch(RECORD))
        record_file.write_text(json.dumps(record), encoding="utf-8")
    record = json.loads(record_file.read_text(encoding="utf-8"))
    licence = record["metadata"]["license"]["id"]
    print(f'Zenodo {record["id"]} — {record["metadata"]["title"]} — licence {licence}')
    if licence != "cc-by-4.0":
        raise ValueError("Check the changed licence before use")
    info = next(f for f in record["files"] if f["key"] == NAME)
    path = CACHE / NAME
    data = path.read_bytes() if path.exists() else fetch(info["links"]["self"])
    if "md5:" + hashlib.md5(data, usedforsecurity=False).hexdigest() != info["checksum"]:
        raise ValueError(f"Zenodo checksum failed. Remove {path} and retry.")
    if not path.exists():
        path.write_bytes(data)
    return path


def sample(path):
    # Merge reversed or repeated pairs before splitting. Skip disagreements and ties.
    pairs = defaultdict(set)
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            a, b = sorted((row["text1"].strip(), row["text2"].strip()))
            pairs[row["language"], a, b].add(row["majority_label"])
    groups = defaultdict(list)
    for (lang, a, b), labels in pairs.items():
        if len(labels) == 1 and "No Majority" not in labels and a and b:
            groups[lang, next(iter(labels))].append((a, b))

    rng = random.Random(2026)
    total = sum(map(len, groups.values()))
    rows = []
    for (lang, label), group in sorted(groups.items()):
        selected = rng.sample(sorted(group), round(min(1200, total) * len(group) / total))
        for i, (a, b) in enumerate(selected):
            rows.append((a, b, lang, label == "Very Similar", i < round(len(selected) * 0.2)))
    return rows


def calibrate(scores, positive):
    grid = np.arange(-1000, 1001) / 1000
    predicted = scores[:, None] >= grid
    tp = predicted[positive].sum(axis=0)
    precision = tp / np.maximum(1, predicted.sum(axis=0))
    recall = tp / positive.sum()
    # Prefer the widest coverage at the precision target and the tightest recall cutoff.
    high = grid[np.flatnonzero(precision >= min(0.90, precision.max()))[0]]
    low = grid[np.flatnonzero((recall >= 0.80) & (grid < high))[-1]]
    return {"HIGH": float(high), "LOW": float(low)}


def main():
    rows = sample(download())
    vectors = embed([text for row in rows for text in row[:2]])
    scores = np.einsum("ij,ij->i", vectors[0::2], vectors[1::2]).astype(float)
    lang, positive, test = map(np.asarray, zip(*(row[2:] for row in rows)))
    cutoffs = calibrate(scores[~test], positive[~test])
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    (data / "thresholds.json").write_text(json.dumps(cutoffs, indent=2) + "\n", encoding="utf-8")

    high, low = cutoffs["HIGH"], cutoffs["LOW"]
    lines = [
        "# Param 2 claim pair calibration", "",
        "Ashkan Kazemi, Kiran Garimella, Devin Gaffney and Scott A. Hale (2021). "
        "[Claim Detection and Matching for Indian Languages](https://zenodo.org/records/4890950). "
        "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).", "",
        f"We sampled {len(rows):,} distinct pairs by language and majority label with seed 2026. "
        "We excluded ties and conflicting labels. Only **Very Similar** counts as positive. "
        "The other three labels count as negative.", "",
        f"We swept cosine thresholds in steps of 0.001 on {(~test).sum()} pairs. "
        f"HIGH = **{high:.3f}** targets 90% precision. LOW = **{low:.3f}** targets 80% recall. "
        "Each cutoff predicts a match at or above that score.", "",
        "| Split | Pairs | Positive | HIGH accuracy | HIGH precision | HIGH recall | LOW accuracy | LOW precision | LOW recall |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, mask in [("Calibration", ~test), ("Held out", test)] + [
        (name, test & (lang == code)) for code, name in LANGUAGES.items()
    ]:
        gold = positive[mask]
        cells = [name, str(len(gold)), str(gold.sum())]
        for threshold in [high, low]:
            pred = scores[mask] >= threshold
            tp = (pred & gold).sum()
            cells.extend([f"{(pred == gold).mean():.1%}",
                          f"{tp / pred.sum():.1%}" if pred.any() else "—",
                          f"{tp / gold.sum():.1%}" if gold.any() else "—"])
        lines.append("| " + " | ".join(cells) + " |")
    lines.extend([
        "", "Language rows use the held-out pairs. A dash means the denominator was zero. "
        "Some individual texts appear in both splits with different partners. "
        "Positive pairs are rare, so accuracy alone can be misleading. "
        "These pair scores do not measure precision after searching the full article index.", "",
    ])
    report = "\n".join(lines)
    (ROOT / "evaluation/kazemi_results.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
