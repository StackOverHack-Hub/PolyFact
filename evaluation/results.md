# Retrieval results

| Language | Method | Total | Answerable | Recall@1 | Recall@5 | MRR | Found precision | Found coverage | False matches | Any false hit |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | Param 2 | 69 | 50 | 88.0% | 98.0% | 0.918 | 100.0% | 18.8% | 0.0% | 10.5% |
| all | BM25 | 69 | 50 | 52.0% | 60.0% | 0.557 | 100.0% | 5.8% | 0.0% | 0.0% |
| hi | Param 2 | 15 | 12 | 100.0% | 100.0% | 1.000 | 100.0% | 20.0% | 0.0% | 0.0% |
| hi | BM25 | 15 | 12 | 25.0% | 41.7% | 0.310 | 100.0% | 6.7% | 0.0% | 0.0% |
| en | Param 2 | 29 | 19 | 89.5% | 100.0% | 0.923 | 100.0% | 24.1% | 0.0% | 10.0% |
| en | BM25 | 29 | 19 | 73.7% | 78.9% | 0.763 | 100.0% | 10.3% | 0.0% | 0.0% |
| hinglish | Param 2 | 25 | 19 | 78.9% | 94.7% | 0.860 | 100.0% | 12.0% | 0.0% | 16.7% |
| hinglish | BM25 | 25 | 19 | 47.4% | 52.6% | 0.508 | — | 0.0% | 0.0% | 0.0% |

Recall and mean reciprocal rank (MRR) use answerable queries before band filtering. MRR uses the full ranking. BM25 omits zero and negative scores. A missing ID contributes zero.

Found precision counts correct top IDs among all queries marked **Fact-check found**. Found coverage counts that band among all queries. False matches count that band among unanswerable queries. Any false hit also counts **Possibly related**. A dash means no eligible queries.

Param 2 uses the app’s cosine and margin rules. BM25 uses a separate, uncalibrated heuristic. The first document must match at least two distinct query words and 80% of distinct query words. The second score must be at most 90% of the first. Otherwise, a 50% word overlap means possibly related. Raw scores are not comparable across methods.
