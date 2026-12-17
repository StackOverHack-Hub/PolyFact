# PolyFact

**Paste a WhatsApp forward. See if Indian fact-checkers already checked it.**

PolyFact is a BharatGen Embeddathon 2026 entry (Problem Statement 1, own problem). You paste a forward in Hindi, English or Hinglish (Hindi in Roman script). PolyFact finds the closest **published** fact-checks from PIB Fact Check, BOOM and Newschecker. It shows the publisher's own verdict, the date and a link. When nothing is close enough, it says **"No fact-check found"**.

PolyFact does not decide what is true. Every verdict on screen comes from a fact-checker. The only model in the product is **Param 2 Embedding**. There are no LLMs, other embedders, re-rankers or generated text.

![PolyFact matching a Hinglish forward to an English Newschecker article](extra/demo-hinglish.jpg)

## Why this is useful for India

Most misinformation in India travels as WhatsApp forwards. These forwards are noisy: emojis, "Forwarded many times", Hinglish, and wrong numbers. Fact-checkers often have already debunked the claim, but in another language or with other words. Keyword search fails here. A Hinglish forward and a Hindi article share almost no words. Param 2 Embedding puts both in the same vector space, so the match works across scripts and languages.

## How it works

1. **Clean the forward (rules only).** `src/clean.py` applies Unicode NFC, then removes URLs, emojis, phone numbers and boilerplate such as "Forwarded many times", "aage bhejo" and "jaldi share karo". It keeps numbers and dates.
2. **Embed the forward** with Param 2 Embedding (one API call).
3. **Search.** Each fact-check is in the index twice: headline alone, and headline + first paragraph. The score of a fact-check is the higher of its two cosine scores. Search is a NumPy matrix product (418 fact-checks, 836 vectors of 2,048 dimensions). No vector database is necessary at this size.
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
| 1 | Offline, when the index is built | Each fact-check headline, and headline + first paragraph. Also the five example forwards on the page, to warm the cache. | `src/index.py` `build()` |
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

Rebuild the data (optional, about 15 minutes, polite 1 request per second):

```bash
.venv/bin/python -m src.scrape      # data/factchecks.jsonl
.venv/bin/python -m src.index       # data/index.npz
```

## Data

| Source | Hindi | English | Total | How we got it |
|---|---:|---:|---:|---|
| [Newschecker](https://newschecker.in/) | 160 | 160 | 320 | WordPress REST API |
| [BOOM](https://www.boomlive.in/fact-check) | 24 | 24 | 48 | RSS feeds |
| [PIB Fact Check](https://pib.gov.in/factcheck.aspx) | 10 | 40 | 50 | Official PIB Fact Check Telegram channel (the PIB page only embeds a social feed) |
| **Total** | **194** | **224** | **418** | |

Fact-checks date from 3 September to 17 December 2026. We store only the claim or headline, the published verdict, a short excerpt (≤ 500 characters), the date and the link. 417 of 418 have a verdict from the publisher (for example from schema.org ClaimReview). The scraper reads `robots.txt` and waits 1 second between requests. All content belongs to its publishers. Each card links back to the original article.

## Evaluation

All numbers below come from `evaluation/`. Run them again with:

```bash
.venv/bin/python -m evaluation.run_eval
.venv/bin/python -m evaluation.calibrate_forwards
.venv/bin/python -m evaluation.kazemi
.venv/bin/python -m unittest evaluation.test_polyfact
```

### Test forwards (`evaluation/queries.csv`)

69 forwards: 15 Hindi (Devanagari), 29 English, 25 Hinglish. 50 have an answer in the corpus. 19 have none (realistic hoaxes that are not in the corpus, for example "hot water kills coronavirus").

**Disclosure:** an AI coding assistant (Claude) wrote these forwards, one for each sampled fact-check, in the style of real forwards. They are test data only; the product never generates text. We set the expected answers before we ran the search. During review we added the other copies of the same claim (the Hindi and English articles of one event, or the same claim checked by two publishers) as correct answers too. One forward (free laptops) we first marked as having no answer. The corpus did have a PIB check for it, so we corrected the label.

**Param 2 Embedding vs BM25 keyword search** (same corpus, same cleaned forwards; full table in [`evaluation/results.md`](evaluation/results.md)):

| Language | Method | Recall@1 | Recall@5 | MRR |
|---|---|---:|---:|---:|
| all (50 answerable) | **Param 2** | **88.0%** | **98.0%** | **0.918** |
| all | BM25 | 52.0% | 60.0% | 0.557 |
| Hindi | **Param 2** | **100.0%** | **100.0%** | **1.000** |
| Hindi | BM25 | 25.0% | 41.7% | 0.310 |
| English | **Param 2** | **89.5%** | **100.0%** | **0.923** |
| English | BM25 | 73.7% | 78.9% | 0.763 |
| Hinglish | **Param 2** | **78.9%** | **94.7%** | **0.860** |
| Hinglish | BM25 | 47.4% | 52.6% | 0.508 |

Embeddings win most where keywords cannot help: Hindi and Hinglish forwards against articles in the other script or language.

### Choosing the "No fact-check found" cutoff

We first calibrated on real WhatsApp tipline data: the human-labelled claim pairs of [Kazemi et al. (2021)](https://zenodo.org/records/4890950) (CC BY 4.0, not copied into this repository). On 1,200 sampled pairs in Bengali, English, Hindi, Malayalam and Tamil, a cutoff of 0.907 separates "Very Similar" pairs with 89.3% precision and 95.4% accuracy on held-out pairs ([`evaluation/kazemi_results.md`](evaluation/kazemi_results.md)). On these small per-language samples (26 to 72 held-out pairs each), the scores behaved consistently across languages.

But those pairs compare one claim with another claim. A forward compared with a fact-check headline scores lower, so the Kazemi cutoff would hide most correct answers. We therefore set the bands on the odd rows of our test forwards and report them on the even rows. LOW was first set at 90% dev recall; after one manual spot-check (a correct Hinglish match fell just below it) we moved it to 95% dev recall, once. ([`evaluation/forward_calibration.md`](evaluation/forward_calibration.md)):

| Split | Found precision | Found coverage | Answerable at or above LOW | Unanswerable marked Found | Unanswerable marked "No fact-check found" |
|---|---:|---:|---:|---:|---:|
| dev (odd rows) | 100.0% | 22.9% | 96.2% | 0.0% | 100.0% |
| test (even rows) | 100.0% | 14.7% | 83.3% | 0.0% | 80.0% |

The design is strict on purpose: "Fact-check found" was never wrong in our tests. Most correct matches show as "Possibly related" with the publisher's verdict, so the reader checks the wording. In our tests no forward without an answer got a "Fact-check found" result.

### Limits

- 69 forwards is a small test set. The dev/test split has only 34 to 35 forwards each.
- The corpus covers about three months and three publishers. Older hoaxes are not in it.
- We do not handle images, video, audio or OCR. Most fact-checks here are about videos, so the forward has to describe the claim in text.
- We tested Hindi, English and Hinglish. The Kazemi check shows that scores are consistent in Bengali, Malayalam and Tamil too, but the corpus has no articles in those languages.

## Languages tested

Hindi (Devanagari), English, Hinglish (Hindi in Roman script). Calibration pairs also in Bengali, Malayalam and Tamil.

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
- **Fact-checks:** [PIB Fact Check](https://pib.gov.in/factcheck.aspx), [BOOM](https://www.boomlive.in/fact-check), [Newschecker](https://newschecker.in/). All verdicts and articles belong to them.
- **Calibration data:** Ashkan Kazemi, Kiran Garimella, Devin Gaffney and Scott A. Hale, *Claim Detection and Matching for Indian Languages*, ACL Findings 2021, [Zenodo](https://zenodo.org/records/4890950), CC BY 4.0.
- **Mismatch warnings idea:** [BahuBhasha-Claim-Match](https://github.com/AARAV-git/BahuBhasha-Claim-Match).
- **Libraries:** FastAPI, Uvicorn, NumPy, Requests, python-dotenv, rank_bm25, Beautiful Soup, lxml.
- **Build tools (not part of the product):** Claude and OpenAI Codex helped write the code.

## License

MIT (code). Fact-check excerpts and links belong to their publishers.
