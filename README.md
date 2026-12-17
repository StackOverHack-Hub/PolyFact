# PolyFact

**Paste a WhatsApp forward. See if a fact-checker already checked it.**

PolyFact is a BharatGen Embeddathon 2026 entry (Problem Statement 1, own problem). You can paste a forward in any of India’s 22 scheduled languages or English, including text in Roman script. PolyFact searches **published** fact-checks from seven publishers. The closest match can be in another language. It shows the publisher's own verdict, the date and a link. When nothing is close enough, it says **"No fact-check found"**.

PolyFact does not decide what is true. Every verdict on screen comes from a fact-checker. **Param 2 Embedding** is the only model PolyFact uses.

![A Hinglish forward in Roman script matched to a Hindi PIB fact-check](extra/demo-hinglish.jpg)

![The best match first, then other related fact-checks with a partial-match bar and a warning](extra/demo-related-matches.jpg)

<img src="extra/demo-mobile-dark.jpg" alt="The page on a phone in dark mode" width="300">

## Why this is useful for India

Most misinformation in India travels as WhatsApp forwards. These forwards are noisy: emojis, "Forwarded many times", Hinglish, and wrong numbers. Fact-checkers often have already debunked the claim, but in another language or with other words. Keyword search fails here. A Hinglish forward and a Hindi article share almost no words. Param 2 Embedding puts both in the same vector space, so the match works across scripts and languages.

## Who it's for

- **People who receive forwards** in family and community WhatsApp groups and want to check one before sharing it, in their own language.
- **Fact-checkers and tipline volunteers**, who can see at once whether a claim was already checked, in any Indian language, and reply with the published link.
- **Teachers, journalists and community moderators** who handle many forwards a day.

## Future plans

- More publishers per language, especially for Manipuri, the weakest language on the IN22 benchmark.
- Clustering incoming forwards with Param 2 to show fact-checkers which unchecked claims are spreading fastest.

## How it works

1. **Clean the forward (rules only).** `src/clean.py` applies Unicode NFC, then removes URLs, emojis, phone numbers and boilerplate such as "Forwarded many times", "aage bhejo" and "jaldi share karo". It keeps numbers and dates.
2. **Embed the forward** with Param 2 Embedding (one API call).
3. **Search.** The index stores two vectors per fact-check. One represents the headline. The other represents the headline and excerpt together. PolyFact uses the higher of their two cosine scores. NumPy searches 1,670 vectors of 2,048 dimensions for 835 fact-checks.
4. **Put the answer in a band:**
   - **Fact-check found**: top score ≥ HIGH (0.866)
   - **Possibly related**: top score ≥ LOW (0.765)
   - **No fact-check found**: below LOW
5. **Show rule-based warnings** when numbers, dates or negation words differ between the forward and the matched claim. The idea comes from [BahuBhasha-Claim-Match](https://github.com/AARAV-git/BahuBhasha-Claim-Match).
6. **Share back.** "Share to WhatsApp" and "Copy reply" give a ready reply with the publisher, the verdict, the headline and the link.

## The page

- **Result line.** A heading with a coloured rule gives the outcome at a glance: green for "Fact-check found", amber for "Possibly related" and grey for "No fact-check found". One sentence under it says what the result means. A missing result does not mean that the message is true.
- **Verdict stamp.** The publisher's verdict shows as a small stamp, in red with ✕ (false, fake, misleading), green with ✓ (true) or amber with ! (partly true, missing context). The colour rules recognize verdict words in English, Hindi and the other regional scripts. Other verdicts show in grey.
- **Match bar.** Each card shows "Strong match" or "Partial match" with a bar and the similarity score. The score measures how close the wording is, not whether the claim is true.
- **Best match first.** The top result has a dark border. Other results follow under "Other related fact-checks".
- **Warnings.** An amber note shows when numbers, dates or negation differ between the forward and the headline.
- **Feedback.** "Is this the right fact-check? Yes / No" saves a label. The message text is saved only if the person ticks "Share my message to improve PolyFact".
- **Examples and input.** Eight example forwards sit in a list with language codes (HI, HINGLISH, EN, BN, TA, TE). The message box has Paste, Clear and a 4,000-character counter. Ctrl+Enter or Cmd+Enter runs the search.
- **Dark mode and mobile.** The page follows the device's light or dark setting and works on narrow phone screens. Placeholder cards show while a search runs. Headings use the device's serif font, so the page loads no web fonts.
- **No outside code.** The page is one HTML file with no external scripts, fonts or trackers.

## Every model call

All embedding calls use **Param 2 Embedding** (`POST https://api-3cf4b59f.bharatgen.com/v1/embeddings`, model `param2-embedding`) through `src/embed.py`.

| # | When | Model input | Code |
|---|---|---|---|
| 1 | Offline, when the index is built | Each fact-check headline, and headline + first paragraph. Also all eight example forwards on the page, to warm the cache. | `src/index.py` `build()` |
| 1b | Offline, during evaluation only (not part of the product) | Both sides of the Kazemi et al. claim pairs, the test forwards, the IN22-Gen and IN22-Hinglish benchmark sentences, and the 26 language-probe sentences | `evaluation/kazemi.py`, `evaluation/run_eval.py`, `evaluation/benchmarks/*.py`, `evaluation/language_probe.py` |
| 1c | Production refresh | Param 2 embeds the headline and the headline plus excerpt for each new or retitled check | `src/refresh.py` |
| 2 | At query time, including WhatsApp | Param 2 embeds the cleaned forward | `src/match.py` → `Index.search()` |

BM25, the forward cleaner and the warnings use plain code. PolyFact uses no translation or transliteration model. The disk cache (`.cache/`) stores embeddings by SHA-256 of model + text. Concurrent requests for the same uncached text can each call the API.

The coding assistants used to write this repository (Claude and OpenAI Codex) are build tools only. They are not part of the product, and the product never calls them.

## Run it

Tested on Python 3.14 (macOS) with a fresh clone.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # paste your BHARATGEN_API_KEY
.venv/bin/uvicorn src.app:app --port 8000 --no-proxy-headers --no-access-log
```

Open http://127.0.0.1:8000. The corpus (`data/factchecks.jsonl`) and its index (`data/index.npz`) are in the repository, so a fresh clone only needs the API key to embed new forwards.

To add recent regional checks and rebuild the index, run these commands. The scraper keeps existing rows and checks for duplicate IDs and URLs. It reads each site’s robots.txt and waits at least one second between requests.

```bash
.venv/bin/python -m src.scrape      # data/factchecks.jsonl
.venv/bin/python -m src.index       # data/index.npz
```

## Production branch

Use `.env.example` as a template for `.env`. Set `BHARATGEN_API_KEY`. Start Redis and Qdrant. When Qdrant is ready, load the bundled index and start the app.

```bash
docker compose build app
docker compose up -d qdrant redis
docker compose run --rm app python -m src.vectorstore migrate
docker compose up -d --wait app
curl -f http://localhost:8000/readyz
```

Repeat these steps after you rebuild the index. Compose keeps the Qdrant collection in a volume. `/healthz` checks the process. `/readyz` also checks the index and vector store.

| Variable | Use or default |
|---|---|
| `BHARATGEN_API_KEY` | Required for uncached Param 2 requests |
| `POLYFACT_DATA_DIR` | Corpus, thresholds and index directory. Defaults to `data/` |
| `QDRANT_URL` | Use Qdrant instead of local NumPy search. Compose sets this URL |
| `REDIS_URL` | Share counters across workers. Compose sets this URL. Otherwise each process counts separately |
| `RATE_PER_MINUTE`, `RATE_PER_DAY` | 20 and 300 requests in fixed windows. Search and feedback share a limit per IP. WhatsApp uses a separate limit per sender |
| `TRUST_PROXY` | Set to `1` only behind a trusted proxy that overwrites `X-Forwarded-For` |
| `DAILY_TOKEN_BUDGET` | API tokens per UTC day. `0` means unlimited. Calls in progress can exceed the limit |
| `SENTRY_DSN` | Enable Sentry error reports without request bodies. Off by default |
| `WEB_CONCURRENCY` | Gunicorn workers in the container. Defaults to 2 |
| `POLYFACT_FAKE_EMBED` | Set to `1` for deterministic offline tests. Use a separate test index |

### Refresh the index

Run `python -m src.refresh` from a checkout with a writable data directory. The command uses the latest date in the corpus minus three days as an exclusive cutoff. It reuses the scraper's robots.txt checks and request delay.

Set `GOOGLE_FACTCHECK_API_KEY` to search Google Fact Check Tools in 13 languages. The [Google API](https://developers.google.com/fact-check/tools/api/reference/rest/v1alpha1/claims/search) accepts `maxAgeDays` and requires a query or publisher filter. PolyFact tries `query=*` first. If the first page is empty or the API rejects that query with HTTP 400, it searches by publisher domain. Google does not document wildcard coverage.

The refresh checks URLs before IDs. It keeps existing IDs and row order, updates changed titles and appends new checks. Only new and retitled checks need embeddings. If the count of new checks exceeds `REFRESH_MAX_NEW` (default 500), the command exits before embedding or replacing either data file. Review the source counts and token use in `.cache/refresh.jsonl`.

The command stages both data files and updates Qdrant if `QDRANT_URL` is set. Stop serving queries while you update a shared collection. Restart the app with the matching files after a refresh. If a remote write fails, use `python -m src.vectorstore migrate` to restore Qdrant from the local index.

For GitHub Actions, set the repository secret `BHARATGEN_API_KEY` and optionally `GOOGLE_FACTCHECK_API_KEY`. You can set `REFRESH_MAX_NEW` as a repository variable. GitHub requires [the workflow on the default branch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) for scheduled runs. The workflow checks out `production` at 21:00 UTC (02:30 IST) each day or on manual dispatch. It carries forward pending data and uses `GITHUB_TOKEN` to push changes only to `data-refresh`. Review that branch before merging. Rebuild the app and migrate Qdrant after deploying a new snapshot.

### Feedback and recalibration

Select **Right fact-check** or **Wrong** on a result. By default, `POST /api/feedback` saves a SHA-256 hash of the cleaned query, the time, fact-check ID, score, band and label in `.cache/feedback.sqlite`. The query column stays NULL unless the user selects **Share my message to improve PolyFact**. This stores the original message. Restrict access to the database. Compose keeps it in the `app_cache` volume across app rebuilds.

Run `python -m evaluation.recalibrate` in a checkout with at least 30 labels that include shared text. For Compose, use a SQLite backup of the container's `/app/.cache/feedback.sqlite` in the checkout's `.cache/` directory. The older half sets the cutoffs. HIGH is the lowest observed score with at least 90% precision. LOW is the fifth percentile of scores marked right. The newer half measures precision and recall at both cutoffs. Languages with at least 50 shared labels get separate rows, grouped by the language of the matched fact-check. The command prints the report and writes `evaluation/recalibration.md`. It leaves `data/thresholds.json` unchanged.

### WhatsApp tipline

1. Create a Meta developer app and add WhatsApp. Connect a business number and obtain a Cloud API access token with permission to send messages.
2. Set `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_APP_SECRET`. Choose a private value for `WHATSAPP_VERIFY_TOKEN`. Set `WHATSAPP_GRAPH_VERSION` if you need a version other than `v21.0`.
3. Start the app behind HTTPS. In Meta, set the callback URL to `https://your-host/whatsapp/webhook`. Enter the same verify token. Subscribe to the `messages` field. Disable request body and query string logging on the proxy to protect messages and the verify token.
4. Send a text forward to the number. The bot uses the same matcher as the website. It returns the band and up to three checks with publisher links.

If a required variable is empty, both webhook routes return 404. The app checks the signature on the raw request before it queues the job. It ignores repeated message IDs for 24 hours and limits requests by a hash of the sender ID. Use Redis to share these checks across workers.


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
.venv/bin/python -m pip install -r requirements-dev.txt
POLYFACT_FAKE_EMBED=1 .venv/bin/python -m unittest discover -s evaluation -p "test_*.py" -t .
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

### Public benchmarks

To check the results beyond our own test forwards, we ran Param 2 (exactly as PolyFact calls it) on published datasets, with BM25 keyword search as the baseline. There was no tuning on test data, every sample uses seed 2026, and brackets are 95% confidence intervals. Full tables, per-language results and raw per-item CSVs are in [`evaluation/benchmarks/RESULTS.md`](evaluation/benchmarks/RESULTS.md).

| Benchmark | What it tests | Param 2 | BM25 |
|---|---|---:|---:|
| [Kazemi et al. 2021](https://zenodo.org/records/4890950) tipline claim pairs, 1,889 pairs, 5 languages | Is pair "Very Similar"? ROC-AUC | **0.987** [0.983, 0.991] | 0.950 [0.940, 0.958] |
| same | Average precision | **0.932** [0.909, 0.952] | 0.649 [0.590, 0.715] |
| same, 689 pairs never used for calibration | F1 at the cutoff fixed beforehand (0.907) | **0.817** [0.745, 0.871] | 0.637 [0.566, 0.703] |
| same, retrieval over all 1,889 claim texts | Recall@1 | 0.754 [0.704, 0.800] | 0.760 [0.710, 0.806] |
| [AI4Bharat IN22-Gen](https://huggingface.co/datasets/mteb/IN22-Gen) (MTEB task), all 22 languages, 200 sentences each | Find the English translation among 1,024 English sentences, accuracy@1 | **98.5%** | 10.5% |
| same | Find the Hindi translation among 1,024 Hindi sentences, accuracy@1 | **98.2%** | 26.8% |
| [IN22-Hinglish](https://huggingface.co/datasets/tinycompany/IN22-Hinglish) (unofficial community set), 200 Roman-script Hindi sentences | Find the Devanagari Hindi sentence, accuracy@1 | **100%** | 24.0% |

What this shows:

- **Telling matches from non-matches:** Param 2 separates matching from non-matching tipline claims much better than keywords. On unseen pairs it made 9 false matches against 80 for BM25.
- **Same-language near-duplicates:** when the tipline claims are near-copies in the same language, keyword search finds them just as well (Recall@1 is equal within the interval). Embeddings help when the words differ.
- **All 22 languages:** Param 2 finds the right English or Hindi sentence 98% of the time, including Bodo, Dogri, Konkani, Sanskrit and Santali (98.5 to 100%) and Kashmiri (95.5%). The weak spot is **Manipuri in Meitei script (75%)**. BM25 is close to useless across scripts.
- **Limits:** IN22 sentences are clean translations, not forwards, and the pool is 1,024 sentences. Kazemi pairs compare tipline messages with each other; only one positive pair links a message to a fact-check article. So these benchmarks test the model behind PolyFact, not the whole service. MultiClaim (access on request) and CheckThat! 2A (English only, ~14k claims) were not run.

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
- The hackathon entry accepts text only. The optional production mode reads image text and transcribes speech. It cannot verify visual content.
- Nine scheduled languages have no articles in this snapshot. Queries in those languages rely on cross-language matches.

## Languages tested

- **Fact-checks in the corpus (14):** Hindi, English, Assamese, Bengali, Gujarati, Kannada, Malayalam, Marathi, Nepali, Odia, Punjabi, Tamil, Telugu, Urdu.
- **Forwards accepted (22 scheduled languages + English):** the 9 languages without a fact-checker (Bodo, Dogri, Kashmiri, Konkani, Maithili, Manipuri, Sanskrit, Santali, Sindhi) match fact-checks in other languages. Kashmiri and Santali failed on our own hand-written forwards, but on the published IN22 benchmark they reach 95.5% and 98.5%, so our test sentences were likely the problem. Manipuri in Meitei script is the real weak spot (75% on IN22).
- **Roman script:** Hinglish is strong; Bengali, Tamil and Telugu in Roman script score lower and more often fall into "Possibly related" or below.

## Repository layout

```
src/            clean.py, embed.py, index.py, vectorstore.py, match.py, scrape.py, refresh.py,
                app.py, ops.py, feedback.py, whatsapp.py, static/index.html
data/           factchecks.jsonl, index.npz, thresholds.json
evaluation/     queries.csv, outputs.csv, results.md, run_eval.py, bm25.py,
                kazemi.py, kazemi_results.md, calibrate_forwards.py, forward_calibration.md,
                language_probe.py, language_coverage.md, recalibrate.py, fixtures/, test_*.py
evaluation/benchmarks/  kazemi_claim_matching.py, in22_crosslingual.py, hinglish_roman.py,
                RESULTS.md, per-item CSVs (IDs and scores only, no dataset text)
extra/          screenshots
```

## Credits

- **Model:** Param 2 Embedding by BharatGen.
- **Fact-checks:** [PIB Fact Check](https://pib.gov.in/factcheck.aspx), [BOOM](https://www.boomlive.in/fact-check), [Newschecker](https://newschecker.in/), [Fact Crescendo](https://factcrescendo.com/), [Vishvas News](https://www.vishvasnews.com/), [Factly](https://factly.in/) and [Nepal Factcheck](https://nepalfactcheck.org/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). All verdicts and articles belong to their publishers.
- **Calibration data:** Ashkan Kazemi, Kiran Garimella, Devin Gaffney and Scott A. Hale, *Claim Detection and Matching for Indian Languages*, ACL Findings 2021, [Zenodo](https://zenodo.org/records/4890950), CC BY 4.0.
- **Mismatch warnings idea:** [BahuBhasha-Claim-Match](https://github.com/AARAV-git/BahuBhasha-Claim-Match).
- **Benchmarks:** [AI4Bharat IN22-Gen](https://huggingface.co/datasets/mteb/IN22-Gen) (CC BY 4.0, via MTEB), [IN22-Hinglish](https://huggingface.co/datasets/tinycompany/IN22-Hinglish) (community dataset). Not copied into this repository.
- **Libraries:** FastAPI, Uvicorn, NumPy, PyArrow, Requests, python-dotenv, rank_bm25, Beautiful Soup, lxml.
- **Build tools (not part of the product):** Claude and OpenAI Codex helped write the code.

## License

MIT (code). Fact-check excerpts and links belong to their publishers.
