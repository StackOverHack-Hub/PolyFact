"""Offline checks for the evaluation CSV and language breakdown."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from evaluation import run_eval


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.enterContext(patch.object(run_eval, "HERE", self.directory))

    def write_queries(self, *tags):
        rows = "".join(f"example claim,{tag},item\n" for tag in tags)
        (self.directory / "queries.csv").write_text("query,lang,expected_id\n" + rows, encoding="utf-8")

    def test_report_includes_each_query_language_for_both_methods(self):
        tags = ("hi", "en", "hinglish", "bn", "sat", "romanized-ta", "romanized-mni", "tanglish")
        self.write_queries(*tags)
        engine = Mock(rows=[dict(id="item", title="example claim", excerpt="")])
        engine.search.return_value = [[(0, 1.0)]] * len(tags)
        report = run_eval.report(list(run_eval.evaluate(engine)))
        for method in ("Param 2", "BM25"):
            self.assertIn(f"| all | {method} | {len(tags)} |", report)
            for tag in tags:
                self.assertEqual(report.count(f"| {tag} | {method} | 1 |"), 1)

    def test_invalid_language_has_row_number(self):
        for tag in ("", "bn|ta", "romanized-"):
            with self.subTest(tag=tag):
                self.write_queries("hi", tag)
                with self.assertRaisesRegex(ValueError, "row 3"):
                    run_eval.read_queries({"item"})
