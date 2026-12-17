# Param 2 claim pair calibration

Ashkan Kazemi, Kiran Garimella, Devin Gaffney and Scott A. Hale (2021). [Claim Detection and Matching for Indian Languages](https://zenodo.org/records/4890950). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

We sampled 1,200 distinct pairs by language and majority label with seed 2026. We excluded ties and conflicting labels. Only **Very Similar** counts as positive. The other three labels count as negative.

We swept cosine thresholds in steps of 0.001 on 959 pairs. HIGH = **0.907** targets 90% precision. LOW = **0.894** targets 80% recall. Each cutoff predicts a match at or above that score.

| Split | Pairs | Positive | HIGH accuracy | HIGH precision | HIGH recall | LOW accuracy | LOW precision | LOW recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Calibration | 959 | 126 | 95.7% | 90.5% | 75.4% | 95.6% | 85.6% | 80.2% |
| Held out | 241 | 33 | 95.4% | 89.3% | 75.8% | 95.4% | 89.3% | 75.8% |
| Bengali | 44 | 5 | 95.5% | 80.0% | 80.0% | 95.5% | 80.0% | 80.0% |
| English | 50 | 8 | 98.0% | 88.9% | 100.0% | 98.0% | 88.9% | 100.0% |
| Hindi | 49 | 11 | 91.8% | 88.9% | 72.7% | 91.8% | 88.9% | 72.7% |
| Malayalam | 72 | 5 | 97.2% | 100.0% | 60.0% | 97.2% | 100.0% | 60.0% |
| Tamil | 26 | 4 | 92.3% | 100.0% | 50.0% | 92.3% | 100.0% | 50.0% |

Language rows use the held-out pairs. A dash means the denominator was zero. Some individual texts appear in both splits with different partners. Positive pairs are rare, so accuracy alone can be misleading. These pair scores do not measure precision after searching the full article index.
