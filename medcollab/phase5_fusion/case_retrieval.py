"""
FAISS Similar-Case Retrieval over Fused 256-d Patient Embeddings.

[DECISION SUPPORT OUTPUT] — Retrieves historically similar cases for clinician reference.
"""

from typing import Any, Dict, List
import faiss
import numpy as np


class SimilarCaseRetriever:
    """Local FAISS index for fast cosine/L2 similarity search over fused patient embeddings."""

    def __init__(self, embedding_dim: int = 256):
        self.embedding_dim = embedding_dim
        self.index = faiss.IndexFlatIP(embedding_dim)  # Inner product on L2-normalized vectors
        self.metadata: List[Dict[str, Any]] = []

    def add_cases(self, embeddings: np.ndarray, case_metadata: List[Dict[str, Any]]) -> None:
        vecs = embeddings.astype(np.float32)
        faiss.normalize_L2(vecs)
        self.index.add(vecs)
        self.metadata.extend(case_metadata)

    def search(self, query_embedding: np.ndarray, top_k: int = 3) -> List[Dict[str, Any]]:
        if self.index.ntotal == 0:
            return []
        q = query_embedding.reshape(1, -1).astype(np.float32)
        faiss.normalize_L2(q)
        scores, indices = self.index.search(q, min(top_k, self.index.ntotal))
        results: List[Dict[str, Any]] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0:
                continue
            results.append({
                "similarity_score": round(float(score), 4),
                **self.metadata[idx],
            })
        return results

