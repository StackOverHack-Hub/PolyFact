"""Offline regression checks. Run with python -m unittest evaluation.test_polyfact."""
import unittest
from unittest.mock import patch

import numpy as np

from src.clean import clean
from src.index import Index
from src.match import HIGH, LOW, band, match, warnings


class PolyFactTests(unittest.TestCase):
    def test_noise_and_numeric_claims(self):
        text = "Forwarded many times 🚨 9-11-2025 300 km ₹1,000 +91 98765 43210 https://x.in aage bhejo"
        self.assertEqual(clean(text), "9-11-2025 300 km ₹1,000")
        self.assertEqual(clean("Share this! २% चार्ज २०२६ jaldi share karo"), "२% चार्ज २०२६")
        self.assertEqual(clean("Forwarded: 👀 +91-9876543210"), "")

    def test_warning_equivalence(self):
        self.assertEqual(warnings("1 Dec 2026 ₹30,000", "१ दिसंबर २०२६ ₹३००००"), [])
        self.assertEqual(warnings("December 1, 2026", "2026-12-01"), [])
        self.assertEqual(warnings("2 May 2025", "1 May 2025"), ["Dates or years differ"])
        self.assertEqual(warnings("2% charge", "5% charge nahi"), ["Numbers differ", "Negation differs"])
        self.assertEqual(warnings("never", "नहीं"), [])

    def test_bands(self):
        self.assertEqual(band(HIGH, HIGH - 0.03), "Fact-check found")
        self.assertEqual(band(HIGH, HIGH - 0.001), "Fact-check found")  # no margin rule: hi/en copies tie
        self.assertEqual(band(LOW, 0), "Possibly related")
        self.assertEqual(band(LOW - 0.001, 0), "No fact-check found")

    def test_rank_each_article_once(self):
        engine = Index.__new__(Index)
        engine.rows = [{"title": "A"}, {"title": "B"}]
        engine.vectors = np.array([[[0, 1], [1, 0]], [[0.8, 0.6], [0, 1]]])
        with patch("src.index.embed", return_value=np.array([[1, 0]])):
            self.assertEqual(engine.search(["claim"]), [[(0, 1.0), (1, 0.8)]])
        with patch("src.index.embed", return_value=np.array([[-1, 0]])):
            self.assertEqual(match(engine, "absent")["results"], [])


if __name__ == "__main__":
    unittest.main()
