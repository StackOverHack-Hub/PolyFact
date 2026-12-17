"""Run with python -m evaluation.run_eval from the project root."""

import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if not __package__:
    sys.path.insert(0, str(HERE.parent))

from evaluation.bm25 import BM25
from src.clean import clean
from src.index import Index
from src.match import band

# Accept ISO codes and query labels such as hinglish, tanglish and romanized-ta.
LANGUAGES = re.compile(r"[a-z]{2,}(?:-[a-z0-9]+)*")
FOUND = "Fact-check found"


def read_queries(ids):
    with (HERE / "queries.csv").open(encoding="utf-8-sig", newline="") as f:
        queries = []
        for line, row in enumerate(csv.DictReader(f), 2):
            query, lang, expected = (row[k].strip() for k in ("query", "lang", "expected_id"))
            lang = lang.lower()
            if (not clean(query) or not LANGUAGES.fullmatch(lang)
                    or any(e not in ids for e in expected.split(";") if e)):
                raise ValueError(f"Check query, language and expected_id in queries.csv row {line}")
            queries.append(dict(query=query, lang=lang, expected_id=expected))
    if not queries:
        raise ValueError("Add at least one query to queries.csv")
    return queries


def evaluate(engine):
    ids = [str(r["id"]) for r in engine.rows]
    queries = read_queries(set(ids))
    bm25 = BM25(engine.rows)
    rankings = engine.search([q["query"] for q in queries], k=len(ids))
    for q, hits in zip(queries, rankings, strict=True):
        param_band = band(hits[0][1], hits[1][1] if len(hits) > 1 else 0.0)
        lexical, bm_band = bm25.search(clean(q["query"]))
        for method, ranking, decision in [("Param 2", hits, param_band), ("BM25", lexical, bm_band)]:
            rank = next((n for n, (i, _) in enumerate(ranking, 1) if ids[i] in q["expected_id"].split(";")), None)
            result = dict(q, method=method, band=decision, rank=rank)
            for n, (i, score) in enumerate(ranking[:5], 1):
                result[f"id_{n}"] = ids[i]
                result[f"score_{n}"] = f"{score:.6f}"
            yield result


def metrics(rows):
    answerable = [r for r in rows if r["expected_id"]]
    absent = [r for r in rows if not r["expected_id"]]
    found = [r for r in rows if r["band"] == FOUND]
    ranks = [r["rank"] for r in answerable]

    def rate(count, group):
        return f"{count / len(group):.1%}" if group else "—"

    return [
        str(len(rows)), str(len(answerable)),
        rate(ranks.count(1), ranks),
        rate(sum(1 for rank in ranks if rank and rank <= 5), ranks),
        f"{sum(1 / r for r in ranks if r) / len(ranks):.3f}" if ranks else "—",
        rate(sum(r["rank"] == 1 for r in found), found),
        rate(len(found), rows),
        rate(sum(r["band"] == FOUND for r in absent), absent),
        rate(sum(r["band"] != "No fact-check found" for r in absent), absent),
    ]


def report(results):
    lines = ["# Retrieval results", ""]
    if len(results) <= 6:
        lines += ["This small sample tests the pipeline. It cannot estimate real-world performance.", ""]
    lines += [
        "| Language | Method | Total | Answerable | Recall@1 | Recall@5 | MRR | Found precision | Found coverage | False matches | Any false hit |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    first = ("hi", "en", "hinglish")
    additional = sorted({r["lang"] for r in results}.difference(first))
    for lang in (None, *first, *additional):
        for method in ("Param 2", "BM25"):
            group = [r for r in results if r["method"] == method and (lang is None or lang == r["lang"])]
            if group:
                lines.append("| " + " | ".join([lang or "all", method, *metrics(group)]) + " |")
    lines += [
        "",
        "Each language row uses the query tag in `queries.csv`. Both methods search all article languages. "
        "A match counts as correct only if its ID is listed in `expected_id`.",
        "",
        "Recall and mean reciprocal rank (MRR) use answerable queries before band filtering. "
        "MRR uses the full ranking. BM25 omits zero and negative scores. A missing ID contributes zero.",
        "",
        "Found precision counts correct top IDs among all queries marked **Fact-check found**. "
        "Found coverage counts that band among all queries. False matches count that band among "
        "unanswerable queries. Any false hit also counts **Possibly related**. A dash means no eligible queries.",
        "",
        "Param 2 uses the app’s cosine and margin rules. BM25 uses a separate, uncalibrated heuristic. "
        "The first document must match at least two distinct query words and 80% of distinct query words. "
        "The second score must be at most 90% of the first. Otherwise, a 50% word overlap means possibly related. "
        "Raw scores are not comparable across methods.",
    ]
    return "\n".join(lines) + "\n"


def main():
    results = list(evaluate(Index()))
    fields = ["query", "lang", "expected_id", "method", "band", "rank"]
    fields += [f"{key}_{i}" for i in range(1, 6) for key in ("id", "score")]
    with (HERE / "outputs.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    summary = report(results)
    (HERE / "results.md").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
