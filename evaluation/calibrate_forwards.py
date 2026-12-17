"""Pick HIGH/LOW on the odd rows of queries.csv (dev) and report them on the even rows (test).

Run after run_eval.py (it reads Param 2 rows of outputs.csv). Kazemi pairs measure claim-vs-claim
similarity; forwards vs fact-check headlines score lower, so the bands are set on forwards.
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).parent
rows = [r for r in csv.DictReader(open(HERE / "outputs.csv", encoding="utf-8")) if r["method"] == "Param 2"]
for r in rows:
    r["s"] = float(r["score_1"])
    r["ok"] = bool(r["expected_id"]) and r["id_1"] in r["expected_id"].split(";")
dev, test = rows[0::2], rows[1::2]


def precision(group, t):
    hit = [r for r in group if r["s"] >= t]
    return sum(r["ok"] for r in hit) / len(hit) if hit else 1.0


grid = [round(0.6 + i / 1000, 3) for i in range(401)]
high = min(t for t in grid if all(precision(dev, u) >= 0.9 for u in grid if u >= t))
answerable = sorted(r["s"] for r in dev if r["expected_id"])
low = round(answerable[int(0.05 * len(answerable))], 3)  # ~95% of answerable dev forwards reach LOW


def report(name, group):
    ans = [r for r in group if r["expected_id"]]
    none = [r for r in group if not r["expected_id"]]
    found = [r for r in group if r["s"] >= high]
    return (f"| {name} | {len(group)} | {precision(group, high):.1%} | {len(found) / len(group):.1%} "
            f"| {sum(r['s'] >= low for r in ans) / len(ans):.1%} "
            f"| {sum(r['s'] >= high for r in none) / max(len(none), 1):.1%} "
            f"| {sum(r['s'] < low for r in none) / max(len(none), 1):.1%} |")


json.dump({"HIGH": high, "LOW": low}, open(HERE.parent / "data/thresholds.json", "w"), indent=2)
out = [
    "# Forward band calibration", "",
    f"HIGH = **{high}** (lowest cutoff with at least 90% top-1 precision on dev). "
    f"LOW = **{low}** (about 95% of answerable dev forwards score at or above it).", "",
    "| Split | Queries | Found precision | Found coverage | Answerable at or above LOW | Unanswerable marked Found | Unanswerable marked No fact-check |",
    "|---|---:|---:|---:|---:|---:|---:|",
    report("dev (odd rows)", dev), report("test (even rows)", test), report("all", rows),
]
(HERE / "forward_calibration.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out))
