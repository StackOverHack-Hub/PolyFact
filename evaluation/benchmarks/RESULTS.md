# PolyFact benchmark results

**Param 2 made fewer false matches on unseen claim pairs.** It made 9 false matches and missed 22 positives. BM25 made 80 false matches and missed 11 positives. When both methods searched the full claim pool, their top-1 results were close.

**Param 2 found the English translation first for 4,336 of 4,400 Indic queries.** Manipuri in Meitei script accounted for 50 of the 64 misses. The language average hides this gap.

[Claim matching](#kazemi-claim-matching) · [IN22-Gen](#in22-gen-cross-language-retrieval) · [Roman-script Hindi](#roman-script-hindi) · [Reproduce the run](#reproduce-the-run)

## How to read the results

We used only Param 2 Embedding through [PolyFact’s embedding client](../../src/embed.py). We scored the supplied sentences by cosine similarity of unit vectors. We used no prompts, query cleaning, or application decision rules. The tests measure the embedding and the stated cutoffs. They do not evaluate the full fact-check service.

**No test data was used for tuning.** Only the earlier Kazemi sample supplied labels for cutoff selection. We used seed **2026** for every sample, bootstrap and tie break. Python’s `random.Random` sampled without replacement. NumPy’s `default_rng` handled resampling and ties.

- BM25 uses [PolyFact’s tokenizer](../bm25.py) and Okapi defaults from `rank_bm25` 0.2.2 (k1 = 1.5, b = 0.75, epsilon = 0.25). It lowercases NFC text and keeps Indic combining marks. We used no translation or transliteration.
- Each retrieval query has one designated target. Accuracy@1 (@1 or R@1) is the fraction with the target first. Recall@5 (R@5) is the fraction with the target in the first five. Mean reciprocal rank (MRR) averages 1 / target rank over the entire pool.
- Both methods rank the same candidates. We break score ties by a random candidate order for each query, shared by both methods. This gives no automatic credit for all-zero scores.
- Metrics range from 0 to 1. Differences can be negative. Brackets give 95% confidence intervals. Bootstrap intervals use the 2.5th and 97.5th percentiles of 1,000 resamples with replacement. Intervals hold the pools, cutoffs and tie order fixed. They do not account for model changes or possible exposure during pretraining.

## Kazemi claim matching

Kazemi, Garimella, Gaffney and Hale (2021), [Claim Detection and Matching for Indian Languages](https://doi.org/10.5281/zenodo.4890950), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [paper](https://aclanthology.org/2021.acl-long.347/) describes messages from WhatsApp tiplines and public groups, along with fact-checked claims. [Per-pair CSV](kazemi_claim_matching.csv)

We trimmed both texts. We merged repeats and reversals within each language, as in [the earlier code](../kazemi.py). The 2,343 rows gave 2,319 distinct pairs. We excluded 424 with no majority and 6 with conflicting labels. All remaining texts were nonempty. Of 1,889 usable pairs, 250 were **Very Similar**. The other three labels counted as negative.

### Pair scores

We used all usable pairs, including the earlier sample. This measures how well the scores separate the labels without a cutoff. BM25 used every distinct text in the pair’s language, including texts from excluded pairs. We averaged the two query directions. Jaccard is the number of shared distinct tokens divided by the number in either text.

ROC-AUC is the probability that a positive pair outscores a negative pair. Ties count half. Average precision (AP) sums precision times the increase in recall at each distinct score. We bootstrapped whole pairs within each reported group. The overall row pools all languages.

<!-- kazemi-scores -->

| Language | Pairs | Positive | Method | ROC-AUC | AP |
| --- | --- | --- | --- | --- | --- |
| All | 1889 | 250 | Param 2 | 0.987 [0.983, 0.991] | 0.932 [0.909, 0.952] |
| All | 1889 | 250 | BM25 | 0.950 [0.940, 0.958] | 0.649 [0.590, 0.715] |
| All | 1889 | 250 | Jaccard | 0.972 [0.963, 0.980] | 0.873 [0.837, 0.904] |
| Bengali | 348 | 38 | Param 2 | 0.985 [0.972, 0.994] | 0.899 [0.819, 0.955] |
| Bengali | 348 | 38 | BM25 | 0.946 [0.920, 0.968] | 0.576 [0.440, 0.747] |
| Bengali | 348 | 38 | Jaccard | 0.975 [0.954, 0.992] | 0.885 [0.803, 0.952] |
| English | 391 | 61 | Param 2 | 0.997 [0.994, 1.000] | 0.987 [0.968, 0.999] |
| English | 391 | 61 | BM25 | 0.974 [0.960, 0.986] | 0.866 [0.775, 0.933] |
| English | 391 | 61 | Jaccard | 0.994 [0.988, 0.999] | 0.972 [0.941, 0.993] |
| Hindi | 382 | 84 | Param 2 | 0.974 [0.956, 0.987] | 0.926 [0.883, 0.960] |
| Hindi | 382 | 84 | BM25 | 0.928 [0.901, 0.950] | 0.755 [0.666, 0.836] |
| Hindi | 382 | 84 | Jaccard | 0.945 [0.921, 0.965] | 0.840 [0.774, 0.897] |
| Malayalam | 565 | 36 | Param 2 | 0.996 [0.990, 0.999] | 0.953 [0.895, 0.988] |
| Malayalam | 565 | 36 | BM25 | 0.967 [0.949, 0.982] | 0.532 [0.396, 0.707] |
| Malayalam | 565 | 36 | Jaccard | 0.991 [0.984, 0.997] | 0.903 [0.826, 0.960] |
| Tamil | 203 | 31 | Param 2 | 0.983 [0.968, 0.996] | 0.920 [0.839, 0.979] |
| Tamil | 203 | 31 | BM25 | 0.875 [0.821, 0.918] | 0.543 [0.374, 0.708] |
| Tamil | 203 | 31 | Jaccard | 0.983 [0.966, 0.996] | 0.908 [0.802, 0.984] |

<!-- /kazemi-scores -->

### Decisions on unseen pairs

We called [kazemi.sample](../kazemi.py) to recover the same 1,200 pairs, sampled by language and label with seed 2026. The [earlier calibration](../kazemi_results.md) targeted 90% precision on 959 pairs and checked the cutoff on 241. We fixed that cutoff in advance. We selected one BM25 cutoff on the 1,200 prior pairs only. We chose the highest observed score that gave maximum F1.

We evaluated both cutoffs only on the **689 other pairs**. Of these, 503 shared at least one text with the prior sample. Both texts had appeared with different partners in 226 cases. The split tests new pairings. Only 186 pairs have two new texts.

Accuracy is the share of decisions that were correct. Precision is the share of predicted matches that were positive. Recall is the share of positives found. F1 is the harmonic mean of precision and recall. We used Wilson intervals for the first three. For F1 we used the [Wilson indirect method of Lam, Gopal and Qian](https://arxiv.org/abs/2309.14621). We calculated a Wilson interval for true positives among pairs predicted or labelled positive. We transformed each endpoint x to 2x / (1 + x).

<!-- kazemi-cutoff -->

Param 2 used cosine ≥ 0.907. BM25 used score ≥ 28.365330981710073.

| Language | Pairs | Positive | Method | Predicted positive | Accuracy | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| All | 689 | 91 | Param 2 | 78 | 0.955 [0.937, 0.968] | 0.885 [0.795, 0.938] | 0.758 [0.661, 0.835] | 0.817 [0.745, 0.871] |
| All | 689 | 91 | BM25 | 160 | 0.868 [0.841, 0.891] | 0.500 [0.423, 0.577] | 0.879 [0.796, 0.931] | 0.637 [0.566, 0.703] |
| Bengali | 126 | 14 | Param 2 | 11 | 0.929 [0.870, 0.962] | 0.727 [0.434, 0.903] | 0.571 [0.326, 0.786] | 0.640 [0.415, 0.817] |
| Bengali | 126 | 14 | BM25 | 25 | 0.897 [0.831, 0.939] | 0.520 [0.335, 0.700] | 0.929 [0.685, 0.987] | 0.667 [0.486, 0.809] |
| English | 142 | 22 | Param 2 | 19 | 0.965 [0.920, 0.985] | 0.947 [0.754, 0.991] | 0.818 [0.615, 0.927] | 0.878 [0.735, 0.949] |
| English | 142 | 22 | BM25 | 35 | 0.908 [0.850, 0.946] | 0.629 [0.463, 0.768] | 1.000 [0.851, 1.000] | 0.772 [0.633, 0.869] |
| Hindi | 140 | 31 | Param 2 | 31 | 0.929 [0.874, 0.961] | 0.839 [0.674, 0.929] | 0.839 [0.674, 0.929] | 0.839 [0.718, 0.914] |
| Hindi | 140 | 31 | BM25 | 47 | 0.814 [0.742, 0.870] | 0.553 [0.412, 0.686] | 0.839 [0.674, 0.929] | 0.667 [0.539, 0.774] |
| Malayalam | 206 | 13 | Param 2 | 9 | 0.981 [0.951, 0.992] | 1.000 [0.701, 1.000] | 0.692 [0.424, 0.873] | 0.818 [0.595, 0.932] |
| Malayalam | 206 | 13 | BM25 | 29 | 0.903 [0.855, 0.936] | 0.379 [0.227, 0.560] | 0.846 [0.578, 0.957] | 0.524 [0.349, 0.693] |
| Tamil | 75 | 11 | Param 2 | 8 | 0.960 [0.889, 0.986] | 1.000 [0.676, 1.000] | 0.727 [0.434, 0.903] | 0.842 [0.606, 0.949] |
| Tamil | 75 | 11 | BM25 | 24 | 0.747 [0.638, 0.831] | 0.333 [0.180, 0.533] | 0.727 [0.434, 0.903] | 0.457 [0.274, 0.653] |

<!-- /kazemi-cutoff -->

### Claim retrieval

Each of the 250 positive pairs supplied two searches. Forward uses the first recorded text as the query. Reverse uses the second. We indexed all 2,373 distinct texts across all five languages, including texts from excluded pairs. We masked the query itself, leaving 2,372 candidates. BM25 used one global index for this task. No cutoff applied.

We averaged both directions for each pair before bootstrapping pairs. We also calculated the difference on the same pairs. The interval for every overall difference includes zero. This sample gives no clear retrieval winner.

<!-- kazemi-retrieval -->

| Language | Queries | Method | R@1 | R@5 | MRR |
| --- | --- | --- | --- | --- | --- |
| All | 500 | Param 2 | 0.754 [0.704, 0.800] | 0.978 [0.960, 0.992] | 0.850 [0.818, 0.878] |
| All | 500 | BM25 | 0.760 [0.710, 0.806] | 0.986 [0.972, 0.998] | 0.856 [0.824, 0.885] |
| All | 500 | Param 2 − BM25 | -0.006 [-0.038, 0.022] | -0.008 [-0.022, 0.004] | -0.006 [-0.027, 0.013] |
| Bengali | 76 | Param 2 | 0.750 [0.618, 0.882] | 0.921 [0.842, 0.987] | 0.823 [0.726, 0.917] |
| Bengali | 76 | BM25 | 0.763 [0.645, 0.882] | 0.921 [0.816, 1.000] | 0.835 [0.736, 0.926] |
| English | 122 | Param 2 | 0.656 [0.549, 0.754] | 0.992 [0.975, 1.000] | 0.810 [0.753, 0.863] |
| English | 122 | BM25 | 0.664 [0.565, 0.762] | 1.000 [1.000, 1.000] | 0.812 [0.753, 0.869] |
| Hindi | 168 | Param 2 | 0.786 [0.702, 0.863] | 0.976 [0.946, 1.000] | 0.861 [0.798, 0.915] |
| Hindi | 168 | BM25 | 0.810 [0.732, 0.881] | 1.000 [1.000, 1.000] | 0.882 [0.834, 0.928] |
| Malayalam | 72 | Param 2 | 0.667 [0.528, 0.806] | 1.000 [1.000, 1.000] | 0.808 [0.730, 0.880] |
| Malayalam | 72 | BM25 | 0.611 [0.472, 0.750] | 0.986 [0.958, 1.000] | 0.774 [0.691, 0.855] |
| Tamil | 62 | Param 2 | 0.968 [0.903, 1.000] | 1.000 [1.000, 1.000] | 0.984 [0.952, 1.000] |
| Tamil | 62 | BM25 | 0.984 [0.952, 1.000] | 1.000 [1.000, 1.000] | 0.992 [0.976, 1.000] |

<!-- /kazemi-retrieval -->

<details>
<summary>Results by query direction</summary>

<!-- kazemi-directions -->

| Language | Direction | Queries | Method | R@1 | R@5 | MRR |
| --- | --- | --- | --- | --- | --- | --- |
| All | forward | 250 | Param 2 | 0.744 [0.684, 0.796] | 0.972 [0.952, 0.992] | 0.844 [0.808, 0.877] |
| All | reverse | 250 | Param 2 | 0.764 [0.708, 0.816] | 0.984 [0.968, 0.996] | 0.857 [0.824, 0.888] |
| All | forward | 250 | BM25 | 0.752 [0.696, 0.804] | 0.984 [0.968, 0.996] | 0.852 [0.817, 0.885] |
| All | reverse | 250 | BM25 | 0.768 [0.712, 0.816] | 0.988 [0.972, 1.000] | 0.860 [0.826, 0.890] |
| Bengali | forward | 38 | Param 2 | 0.763 [0.632, 0.895] | 0.895 [0.789, 0.974] | 0.822 [0.717, 0.921] |
| Bengali | reverse | 38 | Param 2 | 0.737 [0.605, 0.868] | 0.947 [0.868, 1.000] | 0.824 [0.727, 0.916] |
| Bengali | forward | 38 | BM25 | 0.789 [0.658, 0.921] | 0.921 [0.816, 1.000] | 0.846 [0.747, 0.937] |
| Bengali | reverse | 38 | BM25 | 0.737 [0.605, 0.868] | 0.921 [0.816, 1.000] | 0.824 [0.721, 0.917] |
| English | forward | 61 | Param 2 | 0.607 [0.475, 0.721] | 0.984 [0.951, 1.000] | 0.787 [0.716, 0.852] |
| English | reverse | 61 | Param 2 | 0.705 [0.590, 0.820] | 1.000 [1.000, 1.000] | 0.833 [0.765, 0.896] |
| English | forward | 61 | BM25 | 0.623 [0.508, 0.738] | 1.000 [1.000, 1.000] | 0.791 [0.721, 0.855] |
| English | reverse | 61 | BM25 | 0.705 [0.590, 0.820] | 1.000 [1.000, 1.000] | 0.833 [0.768, 0.896] |
| Hindi | forward | 84 | Param 2 | 0.786 [0.690, 0.869] | 0.976 [0.940, 1.000] | 0.858 [0.793, 0.919] |
| Hindi | reverse | 84 | Param 2 | 0.786 [0.690, 0.869] | 0.976 [0.940, 1.000] | 0.863 [0.799, 0.920] |
| Hindi | forward | 84 | BM25 | 0.798 [0.714, 0.881] | 1.000 [1.000, 1.000] | 0.877 [0.823, 0.927] |
| Hindi | reverse | 84 | BM25 | 0.821 [0.750, 0.893] | 1.000 [1.000, 1.000] | 0.887 [0.834, 0.937] |
| Malayalam | forward | 36 | Param 2 | 0.667 [0.500, 0.806] | 1.000 [1.000, 1.000] | 0.809 [0.714, 0.894] |
| Malayalam | reverse | 36 | Param 2 | 0.667 [0.500, 0.806] | 1.000 [1.000, 1.000] | 0.808 [0.715, 0.898] |
| Malayalam | forward | 36 | BM25 | 0.611 [0.444, 0.778] | 0.972 [0.917, 1.000] | 0.775 [0.675, 0.872] |
| Malayalam | reverse | 36 | BM25 | 0.611 [0.472, 0.750] | 1.000 [1.000, 1.000] | 0.774 [0.680, 0.866] |
| Tamil | forward | 31 | Param 2 | 0.968 [0.903, 1.000] | 1.000 [1.000, 1.000] | 0.984 [0.952, 1.000] |
| Tamil | reverse | 31 | Param 2 | 0.968 [0.903, 1.000] | 1.000 [1.000, 1.000] | 0.984 [0.952, 1.000] |
| Tamil | forward | 31 | BM25 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| Tamil | reverse | 31 | BM25 | 0.968 [0.903, 1.000] | 1.000 [1.000, 1.000] | 0.984 [0.952, 1.000] |

<!-- /kazemi-directions -->

</details>

**What this shows.** Param 2 separated pairs well. Its fixed cutoff gave higher precision and lower recall than the BM25 cutoff. The cutoffs had different calibration goals. Small positive counts make several language estimates uncertain.

**Limits.** Among the 250 positive pairs, 142 joined two social-media texts and 107 joined two fact-check texts. Only one joined a social-media text to a fact-check. This gives little evidence about retrieving a fact-check for a new forward. There were 428 distinct query texts. Of these, 54 had several positive partners. Retrieving a different valid partner can count as a miss. Shared texts also make pairs dependent, so pair-based intervals may be too narrow.

## IN22-Gen cross-language retrieval

[Gala et al. (2023)](https://openreview.net/forum?id=vfT4YuzAYA) introduced [AI4Bharat IN22-Gen](https://huggingface.co/datasets/ai4bharat/IN22-Gen). We used the [MTEB test split](https://huggingface.co/datasets/mteb/IN22-Gen), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The task follows the bitext retrieval idea in [MTEB](https://aclanthology.org/2023.eacl-main.148/) and [MMTEB](https://arxiv.org/abs/2502.13595). [Per-query CSV](in22_crosslingual.csv)

We drew 200 of the 1,024 row indices once with seed 2026. We used the same indices in every language. The target is the translation on the same row.

| Direction | Languages | Queries per language | Candidates per query |
| --- | --- | --- | --- |
| Indic → English | All 22 | 200 | All 1,024 English sentences |
| Indic → Hindi | 21, excluding Hindi | 200 | All 1,024 Hindi sentences |
| English → Indic | All 22 | 200 | The 200 sampled sentences in the target language |

The summary gives each language equal weight. We resampled the 200 row indices together across languages. This keeps translations of the same sentence together. The language tables give Wilson intervals for @1. Each method’s R@5 and MRR follow its @1 column.

<!-- in22 -->

| Direction | Languages | Method | @1 | R@5 | MRR |
| --- | --- | --- | --- | --- | --- |
| Indic → English | 22 | Param 2 | 0.9855 [0.9814, 0.9889] | 0.9939 [0.9914, 0.9961] | 0.9892 [0.9862, 0.9919] |
| Indic → English | 22 | BM25 | 0.1052 [0.0807, 0.1321] | 0.1386 [0.1114, 0.1682] | 0.1247 [0.1002, 0.1507] |
| Indic → Hindi | 21 | Param 2 | 0.9819 [0.9774, 0.9862] | 0.9902 [0.9869, 0.9931] | 0.9861 [0.9826, 0.9894] |
| Indic → Hindi | 21 | BM25 | 0.2676 [0.2464, 0.2919] | 0.3350 [0.3119, 0.3607] | 0.3007 [0.2803, 0.3241] |
| English → Indic | 22 | Param 2 | 0.9945 [0.9918, 0.9968] | 0.9989 [0.9977, 0.9998] | 0.9964 [0.9945, 0.9979] |
| English → Indic | 22 | BM25 | 0.1298 [0.1048, 0.1582] | 0.1634 [0.1370, 0.1932] | 0.1583 [0.1328, 0.1866] |

<!-- /in22 -->

**What this shows.** Param 2 usually found the aligned translation across scripts. Manipuri was the weakest language into English (75.0%) and Hindi (71.5%). BM25 gave every candidate zero for 3,681 of 4,400 queries into English and 2,326 of 4,200 into Hindi. Word overlap provides little information in those cases.

**Limits.** This is a subset of IN22GenBitextMining. We sampled queries and selected directions, so these results are not official MTEB scores. The smaller reverse pool makes comparisons across directions unreliable. Translation search always includes an answer. It cannot measure rejection of unrelated claims or accuracy on noisy forwards.

### Indic to English

<!-- to-en -->

| Language | Column | Param 2 @1 | R@5 | MRR | BM25 @1 | R@5 | MRR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Assamese | asm_Beng | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.005 [0.001, 0.028] | 0.010 | 0.011 |
| Bengali | ben_Beng | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.005 [0.001, 0.028] | 0.010 | 0.011 |
| Bodo | brx_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.205 [0.155, 0.266] | 0.270 | 0.240 |
| Dogri | doi_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.215 [0.164, 0.277] | 0.280 | 0.248 |
| Konkani | gom_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.210 [0.159, 0.272] | 0.265 | 0.241 |
| Gujarati | guj_Gujr | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.065 [0.038, 0.108] | 0.075 | 0.075 |
| Hindi | hin_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.210 [0.159, 0.272] | 0.280 | 0.246 |
| Kannada | kan_Knda | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.005 [0.001, 0.028] | 0.005 | 0.009 |
| Kashmiri | kas_Arab | 0.955 [0.917, 0.976] | 1.000 | 0.971 | 0.240 [0.186, 0.304] | 0.300 | 0.270 |
| Maithili | mai_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.000 [0.000, 0.019] | 0.010 | 0.008 |
| Malayalam | mal_Mlym | 0.995 [0.972, 0.999] | 0.995 | 0.995 | 0.160 [0.116, 0.217] | 0.210 | 0.186 |
| Marathi | mar_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.005 [0.001, 0.028] | 0.010 | 0.010 |
| Manipuri | mni_Mtei | 0.750 [0.686, 0.805] | 0.885 | 0.812 | 0.000 [0.000, 0.019] | 0.010 | 0.009 |
| Nepali | npi_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.000 [0.000, 0.019] | 0.015 | 0.011 |
| Odia | ory_Orya | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.000 [0.000, 0.019] | 0.000 | 0.006 |
| Punjabi | pan_Guru | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.210 [0.159, 0.272] | 0.275 | 0.246 |
| Sanskrit | san_Deva | 0.995 [0.972, 0.999] | 1.000 | 0.998 | 0.000 [0.000, 0.019] | 0.000 | 0.006 |
| Santali | sat_Olck | 0.985 [0.957, 0.995] | 0.985 | 0.986 | 0.000 [0.000, 0.019] | 0.005 | 0.006 |
| Sindhi | snd_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.215 [0.164, 0.277] | 0.285 | 0.251 |
| Tamil | tam_Taml | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.175 [0.129, 0.234] | 0.210 | 0.196 |
| Telugu | tel_Telu | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.180 [0.133, 0.239] | 0.240 | 0.211 |
| Urdu | urd_Arab | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.210 [0.159, 0.272] | 0.285 | 0.247 |

<!-- /to-en -->

### Indic to Hindi

<!-- to-hi -->

| Language | Column | Param 2 @1 | R@5 | MRR | BM25 @1 | R@5 | MRR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Assamese | asm_Beng | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.000 [0.000, 0.019] | 0.000 | 0.006 |
| Bengali | ben_Beng | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.005 [0.001, 0.028] | 0.005 | 0.011 |
| Bodo | brx_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.320 [0.259, 0.388] | 0.440 | 0.372 |
| Dogri | doi_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.785 [0.723, 0.836] | 0.880 | 0.830 |
| Konkani | gom_Deva | 0.995 [0.972, 0.999] | 1.000 | 0.998 | 0.530 [0.461, 0.598] | 0.710 | 0.604 |
| Gujarati | guj_Gujr | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.065 [0.038, 0.108] | 0.075 | 0.074 |
| Kannada | kan_Knda | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.000 [0.000, 0.019] | 0.005 | 0.006 |
| Kashmiri | kas_Arab | 0.970 [0.936, 0.986] | 0.995 | 0.982 | 0.170 [0.124, 0.228] | 0.260 | 0.213 |
| Maithili | mai_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.860 [0.805, 0.901] | 0.895 | 0.883 |
| Malayalam | mal_Mlym | 0.995 [0.972, 0.999] | 0.995 | 0.995 | 0.135 [0.094, 0.189] | 0.195 | 0.163 |
| Marathi | mar_Deva | 0.990 [0.964, 0.997] | 1.000 | 0.994 | 0.595 [0.526, 0.661] | 0.750 | 0.663 |
| Manipuri | mni_Mtei | 0.715 [0.649, 0.773] | 0.830 | 0.775 | 0.000 [0.000, 0.019] | 0.000 | 0.005 |
| Nepali | npi_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.720 [0.654, 0.778] | 0.810 | 0.760 |
| Odia | ory_Orya | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.000 [0.000, 0.019] | 0.000 | 0.006 |
| Punjabi | pan_Guru | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.180 [0.133, 0.239] | 0.290 | 0.230 |
| Sanskrit | san_Deva | 0.990 [0.964, 0.997] | 0.995 | 0.993 | 0.140 [0.099, 0.195] | 0.230 | 0.191 |
| Santali | sat_Olck | 0.970 [0.936, 0.986] | 0.985 | 0.976 | 0.000 [0.000, 0.019] | 0.005 | 0.006 |
| Sindhi | snd_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.600 [0.531, 0.665] | 0.770 | 0.679 |
| Tamil | tam_Taml | 0.995 [0.972, 0.999] | 0.995 | 0.996 | 0.155 [0.111, 0.212] | 0.205 | 0.178 |
| Telugu | tel_Telu | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.160 [0.116, 0.217] | 0.225 | 0.193 |
| Urdu | urd_Arab | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.200 [0.150, 0.261] | 0.285 | 0.241 |

<!-- /to-hi -->

### English to Indic

<!-- from-en -->

| Language | Column | Param 2 @1 | R@5 | MRR | BM25 @1 | R@5 | MRR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Assamese | asm_Beng | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.005 [0.001, 0.028] | 0.015 | 0.024 |
| Bengali | ben_Beng | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.015 [0.005, 0.043] | 0.030 | 0.037 |
| Bodo | brx_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.265 [0.209, 0.330] | 0.300 | 0.293 |
| Dogri | doi_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.270 [0.213, 0.335] | 0.315 | 0.304 |
| Konkani | gom_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.255 [0.200, 0.320] | 0.295 | 0.287 |
| Gujarati | guj_Gujr | 0.995 [0.972, 0.999] | 1.000 | 0.998 | 0.075 [0.046, 0.120] | 0.100 | 0.097 |
| Hindi | hin_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.250 [0.195, 0.314] | 0.320 | 0.294 |
| Kannada | kan_Knda | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.005 [0.001, 0.028] | 0.050 | 0.042 |
| Kashmiri | kas_Arab | 0.985 [0.957, 0.995] | 1.000 | 0.991 | 0.280 [0.222, 0.346] | 0.325 | 0.308 |
| Maithili | mai_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.010 [0.003, 0.036] | 0.035 | 0.033 |
| Malayalam | mal_Mlym | 0.990 [0.964, 0.997] | 0.995 | 0.993 | 0.195 [0.146, 0.255] | 0.220 | 0.224 |
| Marathi | mar_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.005 [0.001, 0.028] | 0.020 | 0.027 |
| Manipuri | mni_Mtei | 0.925 [0.880, 0.954] | 0.985 | 0.949 | 0.010 [0.003, 0.036] | 0.025 | 0.031 |
| Nepali | npi_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.000 [0.000, 0.019] | 0.030 | 0.024 |
| Odia | ory_Orya | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.005 [0.001, 0.028] | 0.040 | 0.033 |
| Punjabi | pan_Guru | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.265 [0.209, 0.330] | 0.315 | 0.298 |
| Sanskrit | san_Deva | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.000 [0.000, 0.019] | 0.015 | 0.023 |
| Santali | sat_Olck | 0.990 [0.964, 0.997] | 0.995 | 0.993 | 0.010 [0.003, 0.036] | 0.035 | 0.039 |
| Sindhi | snd_Deva | 0.995 [0.972, 0.999] | 1.000 | 0.998 | 0.255 [0.200, 0.320] | 0.320 | 0.296 |
| Tamil | tam_Taml | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.205 [0.155, 0.266] | 0.235 | 0.231 |
| Telugu | tel_Telu | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.230 [0.177, 0.293] | 0.260 | 0.259 |
| Urdu | urd_Arab | 1.000 [0.981, 1.000] | 1.000 | 1.000 | 0.245 [0.191, 0.309] | 0.295 | 0.279 |

<!-- /from-en -->

## Roman-script Hindi

[tinycompany, IN22-Hinglish](https://huggingface.co/datasets/tinycompany/IN22-Hinglish) is an **unofficial** community derivative of IN22-Gen. Its dataset card states no licence. The Hindi and English candidate pools use the CC BY 4.0 IN22-Gen split cited above. [Per-query CSV](hinglish_roman.csv)

We matched the Hindi field to IN22 Hindi by exact string equality. Each match identified one row. We used seed 2026 to sample from matched rows in file order. We searched the same Roman-script queries against all 1,024 Devanagari Hindi sentences and all 1,024 English sentences. The target in each pool was the matched row. Intervals use Wilson for @1 and R@5, and a query bootstrap for MRR.

<!-- hinglish -->

The file has 896 data rows and one header. Exactly 836 Hindi strings matched. We dropped 60 rows before sampling 200 queries.

| Target | Method | Top-1 hits | @1 | R@5 | MRR |
| --- | --- | --- | --- | --- | --- |
| Hindi | Param 2 | 200 | 1.000 [0.981, 1.000] | 1.000 [0.981, 1.000] | 1.000 [1.000, 1.000] |
| Hindi | BM25 | 48 | 0.240 [0.186, 0.304] | 0.300 [0.241, 0.367] | 0.272 [0.213, 0.330] |
| English | Param 2 | 200 | 1.000 [0.981, 1.000] | 1.000 [0.981, 1.000] | 1.000 [1.000, 1.000] |
| English | BM25 | 184 | 0.920 [0.874, 0.950] | 0.960 [0.923, 0.980] | 0.932 [0.899, 0.963] |

<!-- /hinglish -->

**What this shows.** Param 2 found all 200 targets first in both pools. BM25 did much better into English than into Hindi. For 134 queries, BM25 gave every Hindi candidate zero. Every query had some token overlap with the English pool.

**Limits.** These queries can include English words. The sample excludes rows that failed exact alignment. It cannot establish performance on informal spelling, natural chat or untranslated claims. A perfect sample leaves no variation for the MRR bootstrap. The Wilson lower bound for @1 is 98.1%.

## Benchmarks omitted

- [Pikuliak et al. (2023), MultiClaim](https://zenodo.org/records/7737983) requires a research access request.
- [CheckThat! 2022, Task 2A-English](https://ceur-ws.org/Vol-3180/paper-29.pdf#page=4) is English-only. Its 13,835 Snopes claims alone exceed the embedding budget. The event also had a separate Arabic track.

## Reproduce the run

We used Python 3.14.6, NumPy 2.4.6 and PyArrow 26.0.1. Run these commands from the repository root with the three source files in the paths below. Each script updates its own tables and CSV. The embedding client reuses `.cache/emb.sqlite`.

```sh
.venv/bin/python -m evaluation.benchmarks.kazemi_claim_matching
.venv/bin/python -m evaluation.benchmarks.in22_crosslingual
.venv/bin/python -m evaluation.benchmarks.hinglish_roman
```

IDs start at zero and exclude CSV headers. Kazemi’s `row_id` identifies the first source row for each pair. Its text IDs index the sorted set of trimmed texts. Predictions appear only for unseen pairs. Retrieval fields appear only for positive pairs. IN22 IDs index the original Parquet rows. Hinglish query IDs index the source CSV. Its target IDs index IN22. Ranks start at one. Each `gold_ties` count includes the target itself. The CSVs contain no sentence text.

<details>
<summary>Input files and SHA-256 checksums</summary>

| File | SHA-256 |
| --- | --- |
| `.cache/kazemi/claim_matching_dataset.csv` | `ab88f815633a24336db564db79394e6a5ff2b49b4be5e44fe2372c8807e7e530` |
| `.cache/bench/in22.parquet` | `79c0e20300266fc0a491531b2886c89181b3839d958e1bdfdffb400de9010efd` |
| `.cache/bench/hinglish.csv` | `b58a38b8796435381f0abc5af094a6d79a4787f723fe62d22fead9cd98b81e37` |

</details>

**API use for this run.** Lines 126–350 of `.cache/usage.jsonl` record 225 successful calls, 7,192 new embeddings and 431,671 tokens. No requests failed. The run added 744 Kazemi texts, 1,024 English sentences, 1,024 Hindi sentences, 4,200 other Indic sentences and 200 Hinglish queries. We reused all vectors for reverse searches. A second run reproduced all three CSVs byte for byte with zero new calls.
