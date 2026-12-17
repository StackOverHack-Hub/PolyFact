"""Exercise both the offline embedder and the cache with fake HTTP responses."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

import numpy as np

with patch.dict(os.environ, POLYFACT_FAKE_EMBED="1"):
    from src import embed as client


class EmbeddingTests(unittest.TestCase):
    def setUp(self):
        cache = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(client, "CACHE", cache))
        self.post = self.enterContext(patch.object(client.requests.Session, "post"))
        self.enterContext(patch.dict(os.environ, POLYFACT_FAKE_EMBED="0", BHARATGEN_API_KEY="fake",
                                     DAILY_TOKEN_BUDGET="", REDIS_URL=""))

    def test_fake_vectors(self):
        os.environ["POLYFACT_FAKE_EMBED"] = "1"
        vectors = client.embed(["দাবি", "claim", "দাবি"])
        self.assertEqual(vectors.shape, (3, 2048))
        self.assertEqual(vectors.dtype, np.float32)
        np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-6)
        np.testing.assert_array_equal(vectors[0], vectors[2])
        np.testing.assert_array_equal(vectors[0], client.embed(["দাবি"], fast=True)[0])
        self.assertFalse(np.array_equal(vectors[0], vectors[1]))
        self.assertEqual(client.embed([]).shape, (0, 2048))
        self.assertEqual(list(client.CACHE.iterdir()), [])
        self.post.assert_not_called()

    def test_concurrent_cache_misses(self):
        # All workers must reach the request before any worker writes its result.
        barrier = Barrier(8, timeout=5)

        def request(session, texts, fast=False):
            barrier.wait()
            return client._fake(texts)

        batches = [["shared", str(i), "shared"] for i in range(8)]
        with patch.object(client, "_request", request), ThreadPoolExecutor(max_workers=8) as pool:
            outputs = list(pool.map(client.embed, batches))
        for texts, vectors in zip(batches, outputs):
            np.testing.assert_array_equal(vectors, client._fake(texts))
            np.testing.assert_array_equal(client.embed(texts), vectors)
        self.post.assert_not_called()

    @patch("src.embed.time.sleep")
    def test_request_limits(self, sleep):
        self.post.side_effect = client.requests.Timeout
        for fast, attempts, timeout in ((True, 2, (5, 10)), (False, 6, (10, 100))):
            with self.subTest(fast=fast), self.assertRaises(RuntimeError):
                client.embed(["missing"], fast=fast)
            self.assertEqual(self.post.call_count, attempts)
            self.assertTrue(all(call.kwargs["timeout"] == timeout for call in self.post.call_args_list))
            self.post.reset_mock()

    @patch.dict("src.ops._counters", clear=True)
    @patch("src.embed.time")
    def test_budget_blocks_misses_until_next_utc_day(self, clock):
        os.environ["DAILY_TOKEN_BUDGET"] = "10"
        clock.time.return_value = 86399
        response = self.post.return_value
        response.status_code = 200
        response.json.return_value = {
            "usage": {"total_tokens": 11},
            "data": [{"embedding": [1.0] * client.DIM}],
        }
        first = client.embed(["first"])
        np.testing.assert_array_equal(client.embed(["first"]), first)
        with self.assertRaises(client.BudgetExceeded):
            client.embed(["second"])
        self.post.assert_called_once()
        clock.time.return_value = 86400
        client.embed(["second"])
        self.assertEqual(self.post.call_count, 2)
