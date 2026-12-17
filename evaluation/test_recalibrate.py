"""Synthetic labels only. Keep the deployed thresholds and user feedback untouched."""
import os
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

with patch.dict(os.environ, POLYFACT_FAKE_EMBED="1"):
    from evaluation import recalibrate


def labels(pairs):
    return [dict(ts=f"2026-12-01T12:{i // 60:02}:{i % 60:02}", factcheck_id="a", score=s, label=label)
            for i, (s, label) in enumerate(pairs)]


class RecalibrationTests(unittest.TestCase):
    def test_time_split_and_cutoffs(self):
        older = [(0.95, "right")] * 8 + [(0.9, "wrong"), (0.9, "right"), (0.8, "wrong"),
                                         (0.6, "right")] + [(0.5, "wrong")] * 3
        newer = [(0.99, "right"), (0.91, "wrong"), (0.25, "right"), (0.1, "right")] + [(0.2, "wrong")] * 11
        rows = labels(older + newer)
        tune, test = recalibrate.split(rows[::-1])
        self.assertEqual((tune, test), (rows[:15], rows[15:]))
        self.assertLess(max(r["ts"] for r in tune), min(r["ts"] for r in test))
        high, low = recalibrate.cutoffs(tune)
        self.assertEqual(high, 0.9)
        self.assertAlmostEqual(low, 0.735)
        self.assertEqual(recalibrate.metrics(test, high), (0.5, 1 / 3))

    def test_no_qualifying_score(self):
        self.assertEqual(recalibrate.cutoffs(labels([(1, "wrong")])), (None, None))
        self.assertEqual(recalibrate.cutoffs(labels([(1, "right"), (1, "wrong")])), (None, 1))

    def test_minimum_shared_count_and_language_report(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        report = tmp / "recalibration.md"
        self.enterContext(patch.object(recalibrate, "REPORT", report))
        self.enterContext(patch.object(recalibrate.index, "DATA", tmp))
        rows = labels([(0.8, "right")] * 29)
        self.enterContext(patch.object(recalibrate.feedback, "shared_labels", return_value=rows))
        with self.assertRaisesRegex(SystemExit, "30 labels"):
            recalibrate.main()
        self.assertFalse(report.exists())
        (tmp / "factchecks.jsonl").write_text('{"id":"a","lang":"en"}\n{"id":"b","lang":"hi"}\n')
        rows[:] = labels([(0.8, "right")] * 99)
        for row in rows[1::2]:
            row["factcheck_id"] = "b"
        with redirect_stdout(StringIO()) as output:
            recalibrate.main()
        self.assertEqual(output.getvalue(), report.read_text())
        self.assertIn("| en | 25 | 25 | HIGH | 0.8 | 100.0% | 100.0% |", output.getvalue())
        self.assertNotIn("| hi |", output.getvalue())
        self.assertFalse((tmp / "thresholds.json").exists())
