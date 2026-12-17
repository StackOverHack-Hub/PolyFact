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

    def test_regional_forward_phrases(self):
        for phrase in ("ফরওয়ার্ড", "শেয়ার করুন", "பகிரவும்", "షేర్ చేయండి", "शेअर करा",
                       "શેર કરો", "ਸ਼ੇਅਰ ਕਰੋ", "ಶೇರ್ ಮಾಡಿ", "ഷെയർ ചെയ്യുക", "ସେୟାର କରନ୍ତୁ",
                       "শ্বেয়াৰ কৰক", "شیئر کریں", "forward karo", "Share pannunga"):
            with self.subTest(phrase=phrase):
                self.assertEqual(clean(f"{phrase}: ₹২৫০ 2026"), "₹২৫০ 2026")
        self.assertEqual(clean("ফরওয়ার্ডিং ২০%"), "ফরওয়ার্ডিং ২০%")
        self.assertEqual(clean("forward karoge"), "forward karoge")

    def test_digits_across_scripts(self):
        for digits in ("१२३४५६७८९०", "১২৩৪৫৬৭৮৯০", "੧੨੩੪੫੬੭੮੯੦", "૧૨૩૪૫૬૭૮૯૦",
                       "୧୨୩୪୫୬୭୮୯୦", "௧௨௩௪௫௬௭௮௯௦", "౧౨౩౪౫౬౭౮౯౦", "೧೨೩೪೫೬೭೮೯೦",
                       "൧൨൩൪൫൬൭൮൯൦", "۱۲۳۴۵۶۷۸۹۰", "᱑᱒᱓᱔᱕᱖᱗᱘᱙᱐", "꯱꯲꯳꯴꯵꯶꯷꯸꯹꯰"):
            with self.subTest(digits=digits):
                claim = "₹12,345.67 on 08-09-2026"
                self.assertEqual(warnings(claim, claim.translate(str.maketrans("1234567890", digits))), [])
        self.assertEqual(warnings("₹১૨௩", "₹124"), ["Numbers differ"])

    def test_negation_boundaries(self):
        for word in ("না", "নয়", "মিথ্যা", "இல்லை", "பொய்", "కాదు", "లేదు", "అబద్ధం",
                     "नाही", "खोटे", "નથી", "ખોટું", "ਨਹੀਂ", "ਝੂਠ", "ಇಲ್ಲ", "ಸುಳ್ಳು",
                     "അല്ല", "ഇല്ല", "വ്യാജ", "ନୁହେଁ", "ମିଥ୍ୟା", "নহয়", "ভুৱা",
                     "نہیں", "جھوٹ", "don't", "isn’t"):
            with self.subTest(word=word):
                self.assertEqual(warnings(f"({word})।", "yes"), ["Negation differs"])
        self.assertEqual(warnings("করোনা নাম انہیں notebook", "yes"), [])
        self.assertEqual(warnings("نہیں۔", "no"), [])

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
