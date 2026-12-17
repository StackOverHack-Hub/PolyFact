"""Offline checks of the publisher formats and incremental corpus updates."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

from src import scrape


class ScrapeTests(unittest.TestCase):
    def test_extended_editions_read_second_page(self):
        for lang in ("or", "as", "pa", "kn", "ur"):
            odia = lang == "or"
            base = "https://odia.factcrescendo.com" if odia else f"https://newschecker.in/{lang}"
            old = dict(id=1, date="2026-12-14", link=base + "/old/", class_list=["category-insight"])
            post = dict(id=2, date="2026-12-15", link=base + "/new/", title={"rendered": "New"},
                        content={"rendered": "<p>Claim</p>"}, class_list=["category-false"],
                        fact_claim=[dict(claimreviewed="Claim", assessment="False")])
            pages = [json.dumps([old] * (35 if odia else 50)), json.dumps([post])]
            with self.subTest(lang=lang), patch.object(scrape, "get", side_effect=pages) as get, \
                    patch.object(scrape, "article_label", return_value=""):
                source = scrape.crescendo if odia else scrape.newschecker
                item, = source(lang)
                self.assertEqual((item["lang"], item["title"], item["verdict"]), (lang, "New", "False"))
                self.assertIn("&page=2", get.call_args.args[0])

    def test_refresh_paginates_past_sample_quota_and_ignores_old_rows(self):
        base = "https://example.org"
        posts = [dict(id=i, date="2026-12-15", link=f"{base}/{i}") for i in range(5)]
        posts[0]["date"] = "2026-12-14"
        pages = [json.dumps(posts[i:i + 2]) for i in range(0, 5, 2)]
        with patch.object(scrape, "get", side_effect=pages) as get:
            self.assertEqual(list(scrape.wp_posts(base, 2, since="2026-12-14")), posts[1:])
            self.assertIn("after=2026-12-14T23:59:59&page=3", get.call_args.args[0])

    def test_redirect_checks_destination_robots_before_fetch(self):
        start = "https://first.example/feed"
        redirect = Mock(is_redirect=True, headers={"Location": "https://second.example/private"})
        missing = Mock(status_code=404, is_redirect=False)
        blocked = Mock(status_code=200, is_redirect=False,
                       content=b"\xef\xbb\xbfUser-agent: *\nDisallow: /private")
        with patch.dict(scrape.ROBOTS, clear=True), \
                patch.object(scrape, "request", side_effect=[missing, redirect, blocked]) as request:
            with self.assertRaises(PermissionError):
                scrape.get(start)
            self.assertEqual(request.call_args_list, [call("https://first.example/robots.txt"),
                                                      call(start), call("https://second.example/robots.txt")])

    def test_claim_review_precedes_category(self):
        post = dict(id=12, date="2026-05-10T00:00:00", link="https://tamil.factcrescendo.com/check/",
                    title={"rendered": "A &amp; B"}, content={"rendered": "<p>" + "த" * 600 + "</p>"},
                    class_list=["category-false"])
        page = b'''<script type="application/ld+json">broken</script>
            <script type="application/ld+json">{"@graph":[
            {"@type":"Article","reviewRating":{"alternateName":"Other"}},
            {"@type":"ClaimReview","reviewRating":{"alternateName":"Misleading"}}]}</script>'''
        for data, expected in [(page, "Misleading"), (b"<html></html>", "False")]:
            with self.subTest(expected=expected), patch.object(scrape, "get", side_effect=[json.dumps([post]), data]):
                result, = scrape.crescendo("ta")
                self.assertEqual(result["verdict"], expected)
                self.assertEqual(result["title"], "A & B")
                self.assertEqual(len(result["excerpt"]), 500)
                self.assertEqual(result["date"], "2026-05-10")

    def test_missing_and_conflicting_ratings(self):
        for labels in [[], ["False", "True"], [None, "", "https://example.org/archive"]]:
            self.assertEqual(scrape.single_label(labels), "")

    def test_rss_without_verdict(self):
        feed = """<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
          <item><title>খবর</title><link>https://bangla.boomlive.in/fact-check/story-123</link>
          <pubDate>Tue, 01 Dec 2026 09:00:00 GMT</pubDate>
          <content:encoded><![CDATA[<p>এই খবর</p>]]></content:encoded></item>
          </channel></rss>"""
        with patch.object(scrape, "get", side_effect=[feed.encode(), b"<html></html>"]):
            item, = scrape.regional_feed("BOOM", "bn")
        self.assertEqual((item["lang"], item["date"], item["excerpt"], item["verdict"]),
                         ("bn", "2026-12-01", "এই খবর", ""))

    def test_append_preserves_existing_rows_and_skips_duplicates(self):
        old = scrape.row("old", "Publisher", "hi", "एक", "", "", "2026-01-01", "https://example.org/1")
        new = dict(old, id="new", lang="mr", title="दोन", url="https://example.org/2")
        rows = [dict(old, title="changed"), dict(old, id="duplicate"), new]
        with TemporaryDirectory() as tmp, patch.object(scrape, "OUT", Path(tmp) / "checks.jsonl"), \
                patch.object(scrape, "sources", return_value=[("test", rows, 3)]), patch("builtins.print"):
            scrape.OUT.write_text(json.dumps(old, ensure_ascii=False) + "\n", encoding="utf-8")
            scrape.main()
            scrape.main()
            saved = scrape.OUT.read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(line) for line in saved], [old, new])
