# PolyFact

**Paste a WhatsApp forward. See if a fact-checker already checked it.**

PolyFact is a BharatGen Embeddathon 2026 entry (Problem Statement 1, own problem). You can paste a forward in any of India’s 22 scheduled languages or English, including text in Roman script. PolyFact searches **published** fact-checks from seven publishers. The closest match can be in another language. It shows the publisher's own verdict, the date and a link. When nothing is close enough, it says **"No fact-check found"**.

PolyFact does not decide what is true. Every verdict on screen comes from a fact-checker. The only model in the product is **Param 2 Embedding**. PolyFact uses no LLM, translation model, transliteration model or other embedder.

![PolyFact matching a Hinglish forward to an English Newschecker article](extra/demo-hinglish.jpg)

![A Bengali forward about Burj Khalifa matched to an English fact-check](extra/demo-bengali-to-english.jpg)

## Why this is useful for India

Most misinformation in India travels as WhatsApp forwards. These forwards are noisy: emojis, "Forwarded many times", Hinglish, and wrong numbers. Fact-checkers often have already debunked the claim, but in another language or with other words. Keyword search fails here. A Hinglish forward and a Hindi article share almost no words. Param 2 Embedding puts both in the same vector space, so the match works across scripts and languages.

## How it works

1. **Clean the forward (rules only).** `src/clean.py` applies Unicode NFC, then removes URLs, emojis, phone numbers and boilerplate such as "Forwarded many times", "aage bhejo" and "jaldi share karo". It keeps numbers and dates.
2. **Embed the forward** with Param 2 Embedding (one API call).
3. **Search.** The index stores two vectors per fact-check. One represents the headline. The other represents the headline and excerpt together. PolyFact uses the higher of their two cosine scores. NumPy searches 1,670 vectors of 2,048 dimensions for 835 fact-checks.
4. **Put the answer in a band:**
   - **Fact-check found**: top score ≥ HIGH (0.866)
   - **Possibly related**: top score ≥ LOW (0.765)
   - **No fact-check found**: below LOW
5. **Show rule-based warnings** when numbers, dates or negation words differ between the forward and the matched claim. The idea comes from [BahuBhasha-Claim-Match](https://github.com/AARAV-git/BahuBhasha-Claim-Match).
6. **Share back.** Each card has a "Share to WhatsApp" link with the fact-check URL.

## Every model call

There are exactly two kinds of model calls. Both go to **Param 2 Embedding** (`POST https://api-3cf4b59f.bharatgen.com/v1/embeddings`, model `param2-embedding`). The only client is `src/embed.py`.

| # | When | What is embedded | Code |
|---|---|---|---|
| 1 | Offline, when the index is built | Each fact-check headline, and headline + first paragraph. Also all eight example forwards on the page, to warm the cache. | `src/index.py` `build()` |
| 1b | Offline, during evaluation only | Both sides of the Kazemi et al. claim pairs, and the test forwards | `evaluation/kazemi.py`, `evaluation/run_eval.py` |
| 2 | At query time | The cleaned forward | `src/match.py` → `Index.search()` |

Nothing else in the product calls a model. Every embedding is cached on disk by SHA-256 of model + text (`.cache/`), so the same text never goes to the API twice.

The coding assistants used to write this repository (Claude and OpenAI Codex) are build tools only. They are not part of the product, and the product never calls them.

## Run it

Tested on Python 3.14 (macOS) with a fresh clone.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # paste your BHARATGEN_API_KEY
.venv/bin/uvicorn src.app:app --port 8000
```

Open http://127.0.0.1:8000. The corpus (`data/factchecks.jsonl`) and its index (`data/index.npz`) are in the repository, so a fresh clone only needs the API key to embed new forwards.

To add recent regional checks and rebuild the index, run these commands. The scraper keeps existing rows and checks for duplicate IDs and URLs. It reads each site’s robots.txt and waits at least one second between requests.

```bash
.venv/bin/python -m src.scrape      # data/factchecks.jsonl
.venv/bin/python -m src.index       # data/index.npz
```

## Data

The index contains 835 checks in 14 languages. The first 418 rows are the original Hindi and English checks. The remaining 417 cover 12 more languages. The articles date from 14 September 2023 to 17 December 2026.

| Language | Newschecker | BOOM | PIB Fact Check | Fact Crescendo | Vishvas News | Factly | Nepal Factcheck | Total | With verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Assamese | 30 | — | — | 4 | 3 | — | — | 37 | 37 (100.0%) |
| Bengali | 30 | 2 | — | 4 | 3 | — | — | 39 | 39 (100.0%) |
| English | 160 | 24 | 40 | — | — | — | — | 224 | 224 (100.0%) |
| Gujarati | 30 | — | — | 4 | 3 | — | — | 37 | 36 (97.3%) |
| Hindi | 160 | 24 | 10 | — | — | — | — | 194 | 193 (99.5%) |
| Kannada | 30 | — | — | — | — | — | — | 30 | 28 (93.3%) |
| Malayalam | 30 | — | — | 4 | 3 | — | — | 37 | 36 (97.3%) |
| Marathi | 30 | — | — | 4 | 3 | — | — | 37 | 37 (100.0%) |
| Nepali | — | — | — | — | — | — | 30 | 30 | 30 (100.0%) |
| Odia | — | — | — | 26 | 8 | — | — | 34 | 33 (97.1%) |
| Punjabi | 30 | — | — | — | 3 | — | — | 33 | 33 (100.0%) |
| Tamil | 30 | — | — | 4 | 3 | — | — | 37 | 37 (100.0%) |
| Telugu | — | — | — | — | 8 | 25 | — | 33 | 33 (100.0%) |
| Urdu | 30 | — | — | — | 3 | — | — | 33 | 33 (100.0%) |
| Total | 590 | 50 | 50 | 50 | 40 | 25 | 30 | 835 | 829 (99.3%) |

The scraper uses WordPress REST for Newschecker, Fact Crescendo, Factly and Nepal Factcheck. It uses RSS for BOOM and Vishvas News. The original PIB checks came from the official PIB Fact Check Telegram channel.

Each record contains the headline or claim, a short excerpt (up to 500 characters), the date and the article link. The scraper uses the publisher’s ClaimReview rating when available. It can also use an explicit verdict in a category or a marked fact box. Six records have no usable verdict. The app shows **See article** for them.

## Evaluation

Run the benchmark and offline tests from the project root. The benchmark keeps the current thresholds.

```bash
.venv/bin/python -m evaluation.run_eval
.venv/bin/python -m unittest evaluation.test_polyfact evaluation.test_run_eval evaluation.test_scrape
```

To repeat the separate calibration experiments, use `python -m evaluation.kazemi` for the claim pairs or `python -m evaluation.calibrate_forwards` for the test forwards. The latter rewrites `data/thresholds.json` using the most recent benchmark output.

### Test forwards (`evaluation/queries.csv`)

111 forwards. 85 have an answer in the corpus; 26 have none (realistic hoaxes that are not in the corpus, for example "hot water kills coronavirus").

- 69 in Hindi, English and Hinglish (the first round).
- 24 in 12 regional languages that have their own fact-checks: Assamese, Bengali, Gujarati, Kannada, Malayalam, Marathi, Nepali, Odia, Punjabi, Tamil, Telugu, Urdu (2 each), plus 7 regional hoaxes with no answer.
- 9 cross-language forwards, one each in Maithili, Konkani, Dogri, Sanskrit, Bodo, Sindhi, Kashmiri, Manipuri and Santali. No publisher writes fact-checks in these languages, so the answer is a fact-check in another language.
- 2 in Roman script (Tamil, Bengali).

**Disclosure:** an AI coding assistant (Claude) wrote these forwards, one for each sampled fact-check, in the style of real forwards. They are test data only; the product never generates text. The Bodo, Kashmiri, Manipuri, Santali and Sindhi forwards may be less natural than a native speaker would write. We set the expected answers before we ran the search. During review we added the other copies of the same claim (the same event checked in another language or by another publisher) as correct answers too. One forward (free laptops) we first marked as having no answer; the corpus had a PIB check for it, so we corrected the label.

**Param 2 Embedding vs BM25 keyword search** (835 fact-checks, same cleaned forwards; full table per language in [`evaluation/results.md`](evaluation/results.md)):

| Queries | Method | Recall@1 | Recall@5 | MRR |
|---|---|---:|---:|---:|
| all (85 answerable) | **Param 2** | **89.4%** | **95.3%** | **0.919** |
| all | BM25 | 56.5% | 65.9% | 0.609 |
| Hindi | **Param 2** | **100.0%** | **100.0%** | **1.000** |
| Hindi | BM25 | 16.7% | 33.3% | 0.242 |
| English | **Param 2** | **89.5%** | **100.0%** | **0.923** |
| English | BM25 | 73.7% | 78.9% | 0.763 |
| Hinglish | **Param 2** | **78.9%** | **89.5%** | **0.847** |
| Hinglish | BM25 | 42.1% | 52.6% | 0.482 |
| 12 regional languages, own-language fact-check (24) | Param 2 | 100% | 100% | |
| same | BM25 | 100% | 100% | |
| 9 languages with no fact-checker, cross-language (9) | **Param 2** | **67%** | **78%** | |
| same | BM25 | 0% | 22% | |
| Tamil and Bengali in Roman script (2) | Param 2 | 100% | 100% | |
| same | BM25 | 0% | 50% | |

Embeddings win where keywords cannot help: forwards in another script or language than the fact-check. The regional same-language forwards are close to the headlines, so keyword search also finds them; that row mainly shows the regional corpus works. All 7 regional forwards with no answer got "No fact-check found". The two cross-language failures are Kashmiri and Santali (Ol Chiki script), and Bodo found the right check only at rank 3.

Param 2 coverage per language is also checked directly in [`evaluation/language_coverage.md`](evaluation/language_coverage.md): one claim written in all 22 scheduled languages scores 0.82 to 0.99 against its English version and about 0.44 against an unrelated claim. Rule-based Roman-to-native transliteration made Roman-script matching worse in most cases, so PolyFact does not use it.

### Choosing the "No fact-check found" cutoff

We first calibrated on real WhatsApp tipline data from the human-labelled claim pairs of [Kazemi et al. (2021)](https://zenodo.org/records/4890950) (CC BY 4.0, not copied into this repository). On 1,200 sampled pairs in Bengali, English, Hindi, Malayalam and Tamil, a cutoff of 0.907 separates "Very Similar" pairs with 89.3% precision and 95.4% accuracy on held-out pairs ([`evaluation/kazemi_results.md`](evaluation/kazemi_results.md)). On these small per-language samples (26 to 72 held-out pairs each), the scores behaved consistently across languages.

A forward compared with a fact-check headline often scores lower than two versions of the same claim. The Kazemi cutoff would hide most correct answers. We set the bands on the odd rows of the test forwards and checked them on the even rows. We raised the target for development recall from 90% to 95% after one correct Hinglish match fell just below the cutoff. The [calibration table](evaluation/forward_calibration.md) uses the original 418 checks. The expanded index keeps the same thresholds.

| Split | Found precision | Found coverage | Answerable at or above LOW | Unanswerable marked Found | Unanswerable marked "No fact-check found" |
|---|---:|---:|---:|---:|---:|
| dev (odd rows) | 100.0% | 22.9% | 96.2% | 0.0% | 100.0% |
| test (even rows) | 100.0% | 14.7% | 83.3% | 0.0% | 80.0% |

The design is strict on purpose: "Fact-check found" was never wrong in our tests. Most correct matches show as "Possibly related" with the publisher's verdict, so the reader checks the wording. In our tests no forward without an answer got a "Fact-check found" result.

### Limits

- 111 forwards is a small test set, with only 1 to 3 forwards for most regional languages. The dev/test split for the bands has only 34 to 35 forwards each.
- Article counts and dates vary by language. Some regional feeds contain older checks.
- We do not handle images, video, audio or OCR. Most fact-checks here are about videos, so the forward has to describe the claim in text.
- Nine scheduled languages have no articles in this snapshot. Queries in those languages rely on cross-language matches.

## Languages tested

- **Fact-checks in the corpus (14):** Hindi, English, Assamese, Bengali, Gujarati, Kannada, Malayalam, Marathi, Nepali, Odia, Punjabi, Tamil, Telugu, Urdu.
- **Forwards accepted (22 scheduled languages + English):** the 9 languages without a fact-checker (Bodo, Dogri, Kashmiri, Konkani, Maithili, Manipuri, Sanskrit, Santali, Sindhi) match fact-checks in other languages. Kashmiri and Santali worked worst in our tests.
- **Roman script:** Hinglish is strong; Bengali, Tamil and Telugu in Roman script score lower and more often fall into "Possibly related" or below.

## Repository layout

```
src/            clean.py, embed.py (only model client), index.py, match.py, scrape.py, app.py, static/index.html
data/           factchecks.jsonl, index.npz, thresholds.json
evaluation/     queries.csv, outputs.csv, results.md, run_eval.py, bm25.py,
                kazemi.py, kazemi_results.md, calibrate_forwards.py, forward_calibration.md, test_polyfact.py
extra/          screenshot
```

## Credits

- **Model:** Param 2 Embedding by BharatGen.
- **Fact-checks:** [PIB Fact Check](https://pib.gov.in/factcheck.aspx), [BOOM](https://www.boomlive.in/fact-check), [Newschecker](https://newschecker.in/), [Fact Crescendo](https://factcrescendo.com/), [Vishvas News](https://www.vishvasnews.com/), [Factly](https://factly.in/) and [Nepal Factcheck](https://nepalfactcheck.org/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). All verdicts and articles belong to their publishers.
- **Calibration data:** Ashkan Kazemi, Kiran Garimella, Devin Gaffney and Scott A. Hale, *Claim Detection and Matching for Indian Languages*, ACL Findings 2021, [Zenodo](https://zenodo.org/records/4890950), CC BY 4.0.
- **Mismatch warnings idea:** [BahuBhasha-Claim-Match](https://github.com/AARAV-git/BahuBhasha-Claim-Match).
- **Libraries:** FastAPI, Uvicorn, NumPy, Requests, python-dotenv, rank_bm25, Beautiful Soup, lxml.
- **Build tools (not part of the product):** Claude and OpenAI Codex helped write the code.

## License

MIT (code). Fact-check excerpts and links belong to their publishers.
