# Forward band calibration

HIGH = **0.866** (lowest cutoff with at least 90% top-1 precision on dev). LOW = **0.765** (about 95% of answerable dev forwards score at or above it).

| Split | Queries | Found precision | Found coverage | Answerable at or above LOW | Unanswerable marked Found | Unanswerable marked No fact-check |
|---|---:|---:|---:|---:|---:|---:|
| dev (odd rows) | 35 | 100.0% | 22.9% | 96.2% | 0.0% | 100.0% |
| test (even rows) | 34 | 100.0% | 14.7% | 83.3% | 0.0% | 80.0% |
| all | 69 | 100.0% | 18.8% | 90.0% | 0.0% | 89.5% |
