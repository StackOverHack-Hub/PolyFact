"""Run from the repo root with python -m evaluation.benchmarks.in22_crosslingual."""
import random

import numpy as np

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

LANGUAGES = {
    "asm_Beng": "Assamese", "ben_Beng": "Bengali", "brx_Deva": "Bodo",
    "doi_Deva": "Dogri", "gom_Deva": "Konkani", "guj_Gujr": "Gujarati",
    "hin_Deva": "Hindi", "kan_Knda": "Kannada", "kas_Arab": "Kashmiri",
    "mai_Deva": "Maithili", "mal_Mlym": "Malayalam", "mar_Deva": "Marathi",
    "mni_Mtei": "Manipuri", "npi_Deva": "Nepali", "ory_Orya": "Odia",
    "pan_Guru": "Punjabi", "san_Deva": "Sanskrit", "sat_Olck": "Santali",
    "snd_Deva": "Sindhi", "tam_Taml": "Tamil", "tel_Telu": "Telugu",
    "urd_Arab": "Urdu",
}


def language_cells(rows):
    cells = []
    for method in METHODS:
        metrics = rank_metrics([r[method + "_rank"] for r in rows])
        _, top5, mrr = metrics.mean(axis=0)
        cells.extend([interval(wilson(metrics[:, 0].sum(), len(rows))), f"{top5:.3f}", f"{mrr:.3f}"])
    return cells


def macro(direction, groups):
    rows = []
    for method, name in METHODS.items():
        # Average languages within each aligned sentence before resampling sentences.
        ranks = [[r[method + "_rank"] for r in group] for group in groups.values()]
        estimates = bootstrap_means(rank_metrics(ranks).mean(axis=0))
        rows.append([direction, len(groups), name, *[interval(v, 4) for v in estimates]])
    return rows


def main():
    data = read_in22()
    if set(data) != set(LANGUAGES) | {EN}:
        raise ValueError("Unexpected language columns")
    ids = random.Random(SEED).sample(range(len(data[EN])), 200)
    rng = np.random.default_rng(SEED)
    english = [data[EN][i] for i in ids]
    pools = {lang: Pool(data[lang]) for lang in (EN, HI)}
    to_en, to_hi, from_en = {}, {}, {}
    for lang in sorted(LANGUAGES):
        queries = [data[lang][i] for i in ids]
        to_en[lang] = bitext(lang, EN, queries, ids, ids, pools[EN], rng)
        if lang != HI:
            to_hi[lang] = bitext(lang, HI, queries, ids, ids, pools[HI], rng)
        from_en[lang] = bitext(EN, lang, english, ids, ids, Pool(queries, ids), rng)

    outputs, summaries, sections = [], [], {}
    for key, direction, groups in [
        ("to-en", "Indic → English", to_en),
        ("to-hi", "Indic → Hindi", to_hi),
        ("from-en", "English → Indic", from_en),
    ]:
        summaries.extend(macro(direction, groups))
        by_language = []
        for code, rows in groups.items():
            outputs.extend(rows)
            by_language.append([LANGUAGES[code], code, *language_cells(rows)])
        sections[key] = table(["Language", "Column", "Param 2 @1", "R@5", "MRR",
                               "BM25 @1", "R@5", "MRR"], by_language)
    summary = table(["Direction", "Languages", "Method", "@1", "R@5", "MRR"], summaries)
    save(__file__, outputs, {"in22": summary, **sections})
    print(summary)


if __name__ == "__main__":
    main()
