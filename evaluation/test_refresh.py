"""Refresh only temp files, with recorded or synthetic publisher responses."""
import json
import os
import unittest
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

with patch.dict(os.environ, POLYFACT_FAKE_EMBED="1"):
    from src import embed, index, refresh, scrape
    from src.vectorstore import QdrantStore


def check(key, title, day="2026-05-13"):
    return scrape.row(key, "Publisher", "en", title, "Excerpt", "False", day, f"https://example.org/{key}")


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, POLYFACT_FAKE_EMBED="1", GOOGLE_FACTCHECK_API_KEY="",
                                     REFRESH_MAX_NEW="", QDRANT_URL="", REDIS_URL=""))
        self.data = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(index, "DATA", self.data))
        self.enterContext(patch.object(embed, "CACHE", self.data / ".cache"))
        self.enterContext(patch("sys.stdout", StringIO()))
        self.sources = self.enterContext(patch.object(scrape, "sources", return_value=[]))
        self.get = self.enterContext(patch("src.refresh.requests.get"))
        self.rows = [check("schools", "Old"), check("prices", "Unchanged", "2026-05-01")]
        self.corpus, self.index = self.data / "factchecks.jsonl", self.data / "index.npz"
        self.corpus.write_text("\n".join(map(json.dumps, self.rows)), encoding="utf-8")
        self.vectors = embed.embed(index.documents(self.rows)).reshape(2, 2, -1)
        np.savez(self.index, ids=["schools", "prices"], vectors=self.vectors)

    def report(self):
        return json.loads((embed.CACHE / "refresh.jsonl").read_text().splitlines()[-1])

    def test_normalization(self):
        self.assertEqual(refresh.normalize_url("HTTPS://Example.ORG:8080/A/b/?q=1#frag"),
                         "https://example.org:8080/A/b")
        self.assertEqual(refresh.normalize_url("http://example.org/"), "http://example.org")
        self.assertEqual(refresh.normalize_url("javascript:alert(1)"), "")

    def test_since_dedupe_and_only_changed_vectors(self):
        updated = dict(check("alias", "New"), url="https://EXAMPLE.org/schools/?x=1")
        added = check("fares", "Added")
        rows = [check("old", "Too old", "2026-05-10"), check("invalid", "Bad date", "May 11, 20"),
                updated, added, dict(updated, title="Stale duplicate", url="https://example.org/alias"),
                dict(added, id="other", url=added["url"] + "/#fragment"),
                dict(added, url=added["url"] + "-other"), self.rows[0]]
        self.sources.return_value = [("Publisher", rows, None)]
        store = QdrantStore(":memory:")
        store.migrate(self.vectors)
        with patch.dict(os.environ, QDRANT_URL=":memory:"), patch.object(refresh, "QdrantStore", return_value=store), \
                patch.object(store, "upsert", wraps=store.upsert) as upsert, \
                patch.object(embed, "embed", wraps=embed.embed) as call:
            refresh.main()
            call.assert_called_once_with(["New", "New Excerpt", "Added", "Added Excerpt"])
            self.assertEqual(upsert.call_args.args[1], [0, 2])
        self.sources.assert_called_once_with(include_original=True, since="2026-05-10")
        saved = index.Index()
        self.assertEqual(saved.rows, [dict(updated, id="schools"), self.rows[1], added])
        np.testing.assert_array_equal(saved.vectors, embed.embed(index.documents(saved.rows)).reshape(3, 2, -1))
        self.assertEqual(self.report()["sources"]["Publisher"], dict(found=6, new=1, updated=1, failed=1))
        self.get.assert_not_called()

    def test_no_changes_only_appends_report(self):
        self.sources.return_value = [("Publisher", self.rows, None)]
        with patch.object(embed, "embed") as call, patch.object(os, "replace") as replace:
            refresh.main()
            refresh.main()
        call.assert_not_called()
        replace.assert_not_called()
        self.assertEqual(len((embed.CACHE / "refresh.jsonl").read_text().splitlines()), 2)
        self.assertTrue(self.report()["ok"])

    def test_google_mapping_paging_and_existing_url(self):
        page = json.loads((Path(__file__).parent / "fixtures/google_claims.json").read_text())
        self.get.return_value.json.side_effect = [page, {}]
        first, second = refresh.google_rows("key", "en", 4)
        self.assertEqual(first, dict(id="gfc-199a7cf96271", source="Example Checks", lang="en",
                                     title="Schools remain open on Monday", excerpt="Schools will close on Monday",
                                     verdict="False", date="2026-05-13", url="https://example.org/schools"))
        self.assertEqual(second["title"], "Rail fares are unchanged")
        params = dict(languageCode="en", maxAgeDays=4, query="*", pageSize=100)
        self.assertEqual([c.kwargs["params"] for c in self.get.call_args_list],
                         [params, dict(params, pageToken="example-page-2")])
        self.get.assert_any_call(refresh.GOOGLE_URL, headers={"X-Goog-Api-Key": "key"}, params=params,
                                 timeout=35, allow_redirects=False)
        with patch.dict(os.environ, GOOGLE_FACTCHECK_API_KEY="key"), \
                patch.object(refresh, "google_rows", return_value=[first, second]) as google:
            refresh.main()
            self.assertEqual([call.args[1] for call in google.call_args_list], refresh.LANGUAGES)
        self.assertEqual(index.corpus(), self.rows + [second])

    def test_empty_broad_search_retries_by_publisher(self):
        self.get.return_value.json.return_value = {}
        self.assertEqual(list(refresh.google_rows("key", "or", 3)), [])
        params = [call.kwargs["params"] for call in self.get.call_args_list]
        self.assertEqual([p["reviewPublisherSiteFilter"] for p in params[1:]], list(refresh.PUBLISHERS))
        self.assertTrue(all(p["languageCode"] == "or" and p["maxAgeDays"] == 3 for p in params))

    def test_default_guard_before_embeddings_and_writes(self):
        self.sources.return_value = [("Publisher", (check(str(i), "New") for i in range(501)), None)]
        before = [self.corpus.read_bytes(), self.index.read_bytes()]
        with patch.object(embed, "embed") as call, self.assertRaisesRegex(SystemExit, "REFRESH_MAX_NEW=500"):
            refresh.main()
        call.assert_not_called()
        self.assertEqual([self.corpus.read_bytes(), self.index.read_bytes()], before)
        self.assertFalse(self.report()["ok"])

    def test_second_replace_fails_and_restores_corpus(self):
        self.sources.return_value = [("Publisher", [check("new", "New")], None)]
        before = [self.corpus.read_bytes(), self.index.read_bytes()]
        replace = os.replace

        def fail_index(tmp, target):
            if target == self.index:
                raise OSError("second replace failed")
            replace(tmp, target)

        with patch.object(os, "replace", side_effect=fail_index), self.assertRaisesRegex(OSError, "second"):
            refresh.main()
        self.assertEqual([self.corpus.read_bytes(), self.index.read_bytes()], before)
        self.assertFalse(self.report()["ok"])

    @patch.dict(os.environ, QDRANT_URL=":memory:")
    @patch.object(refresh, "QdrantStore")
    def test_upsert_failure_restores_both_local_files(self, store):
        self.sources.return_value = [("Publisher", [check("new", "New")], None)]
        store.return_value.upsert.side_effect = RuntimeError("Qdrant unavailable")
        before = [self.corpus.read_bytes(), self.index.read_bytes()]
        with self.assertRaisesRegex(RuntimeError, "Qdrant unavailable"):
            refresh.main()
        self.assertEqual([self.corpus.read_bytes(), self.index.read_bytes()], before)
        self.assertFalse(self.report()["ok"])

    def test_failed_source_does_not_stop_others(self):
        def blocked():
            raise PermissionError
            yield

        self.sources.return_value = [("blocked", blocked(), None), ("ok", [check("new", "New")], None)]
        with patch("sys.stderr", StringIO()):
            refresh.main()
        self.assertEqual(self.report()["sources"]["blocked"]["failed"], 1)
        self.assertEqual(len(index.corpus()), 3)
