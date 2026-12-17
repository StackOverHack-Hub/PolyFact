"""Search two vectors per fact-check. Run python -m src.vectorstore migrate to load Qdrant."""

import os
import sys

import numpy as np
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ApiException

from src.embed import DIM

COLLECTION = "polyfact"


class NumpyStore:
    def __init__(self, vectors):
        self.vectors = vectors

    def ready(self, rows):
        return self.vectors.shape == (rows, 2, DIM)

    def search(self, vector, k):
        matrix = self.vectors.reshape(2 * len(self.vectors), -1)
        scores = (matrix @ vector).reshape(-1, 2).max(axis=1).clip(-1, 1)
        ranking = np.argsort(-scores, kind="stable")[:k]
        return [(int(i), float(scores[i])) for i in ranking]


class QdrantStore:
    def __init__(self, url):
        self.client = QdrantClient(url, check_compatibility=False)

    def ready(self, rows):
        try:
            return self.client.count(COLLECTION).count == 2 * rows
        except (ApiException, ValueError):
            return False

    def search(self, vector, k):
        try:
            hits = self.client.query_points(COLLECTION, query=vector, limit=2 * k).points
        except (ApiException, ValueError) as exc:
            raise RuntimeError("Qdrant search failed") from exc
        scores = {}
        for hit in hits:
            row = hit.payload["row_idx"]
            scores[row] = max(scores.get(row, -1.0), min(hit.score, 1.0))
        return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))[:k]

    def upsert(self, vectors, positions):
        # Flatten in row order so each point ID is 2 * row_idx + variant.
        ids = [2 * i + variant for i in positions for variant in (0, 1)]
        self.client.upload_collection(
            COLLECTION, vectors=vectors.reshape(len(ids), DIM), ids=ids,
            payload=({"row_idx": i // 2} for i in ids), wait=True,
        )

    def migrate(self, vectors):
        if not self.client.collection_exists(COLLECTION):
            self.client.create_collection(
                COLLECTION, vectors_config=models.VectorParams(size=DIM, distance=models.Distance.COSINE)
            )
        self.upsert(vectors, range(len(vectors)))
        # A smaller replacement corpus must not leave hits for removed rows.
        self.client.delete(COLLECTION, models.Filter(must=[
            models.FieldCondition(key="row_idx", range=models.Range(gte=len(vectors)))
        ]), wait=True)


if __name__ == "__main__":
    from src.index import DATA

    if sys.argv[1:] != ["migrate"] or not os.getenv("QDRANT_URL"):
        sys.exit("Set QDRANT_URL and run python -m src.vectorstore migrate")
    with np.load(DATA / "index.npz") as index:
        QdrantStore(os.environ["QDRANT_URL"]).migrate(index["vectors"])
