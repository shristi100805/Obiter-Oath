"""Hybrid search: fuse BM25 and dense rankings with reciprocal rank fusion (RRF).

RRF scores a chunk by sum(weight / (rrf_k + rank)) over each ranking it appears in, so it
needs no score calibration between keyword and embedding scores.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from obiter.index.bm25 import Hit


class Searcher(Protocol):
    def search(self, query: str, k: int = 10) -> list[Hit]: ...


def rrf(rankings: Sequence[Sequence[Hit]], weights: Sequence[float] | None = None, rrf_k: int = 60) -> list[Hit]:
    weights = weights or [1.0] * len(rankings)
    scores: dict[str, float] = {}
    for ranking, w in zip(rankings, weights):
        for hit in ranking:
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + w / (rrf_k + hit.rank)
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [Hit(cid, s, r) for r, (cid, s) in enumerate(ordered, start=1)]


class HybridIndex:
    def __init__(self, searchers: Sequence[Searcher], weights: Sequence[float] | None = None,
                 depth: int = 50, rrf_k: int = 60):
        self.searchers, self.weights, self.depth, self.rrf_k = searchers, weights, depth, rrf_k

    def search(self, query: str, k: int = 10) -> list[Hit]:
        rankings = [s.search(query, k=self.depth) for s in self.searchers]
        return rrf(rankings, self.weights, self.rrf_k)[:k]
