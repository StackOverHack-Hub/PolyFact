"""Exercise both search backends with Qdrant's in-memory client."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from src.embed import DIM
from src.index import Index
from src.vectorstore import NumpyStore, QdrantStore


class VectorStoreTests(unittest.TestCase):
    def test_migration_and_max_score_per_row(self):
        vectors = np.zeros((3, 2, DIM), dtype=np.float32)
        vectors[:, :, :2] = [[[0.6, 0.8], [0.8, 0.6]], [[0.96, 0.28], [1, 0]], [[0, 1], [-1, 0]]]
        query = vectors[1, 1]
        store = QdrantStore(":memory:")
        self.addCleanup(store.client.close)
        self.assertFalse(store.ready(3))
        with self.assertRaises(RuntimeError):
            store.search(query, k=2)
        store.migrate(vectors)
        self.assertTrue(store.ready(3))
        self.assertEqual(store.client.retrieve("polyfact", [3])[0].payload, {"row_idx": 1})
        for backend in (NumpyStore(vectors), store):
            hits = backend.search(query, k=2)
            self.assertEqual([i for i, _ in hits], [1, 0])
            np.testing.assert_allclose([score for _, score in hits], [1, 0.8])
        store.migrate(vectors[:1])
        self.assertTrue(store.ready(1))
        self.assertFalse(store.ready(3))

    def test_index_checks_ids_and_uses_fast_queries(self):
        with TemporaryDirectory() as tmp, patch("src.index.DATA", Path(tmp)), patch.dict(
            os.environ, QDRANT_URL=":memory:"
        ):
            (Path(tmp) / "factchecks.jsonl").write_text('{"id": "a"}\n')
            path = Path(tmp) / "index.npz"
            np.savez(path, ids=["b"])
            with self.assertRaisesRegex(ValueError, "Corpus changed"):
                Index()
            np.savez(path, ids=["a"])
            index = Index()
            self.addCleanup(index.store.client.close)
            self.assertFalse(index.ready())
            vectors = np.ones((1, 2, DIM), dtype=np.float32)
            index.store.migrate(vectors)
            self.assertTrue(index.ready())
            with patch("src.index.embed", return_value=vectors[0, :1]) as embed:
                results = index.search(["", "  claim  "])
            embed.assert_called_once_with(["claim"], fast=True)
            self.assertEqual(results[0], [])
            self.assertEqual(results[1][0][0], 0)
