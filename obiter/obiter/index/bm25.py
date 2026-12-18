"""BM25 keyword index over chunks: the baseline every other retriever must beat.

Usage: python -m obiter.index.bm25 "punishment for cheating"
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass

from rank_bm25 import BM25Okapi

from obiter.ingest.chunk import Chunk

# Small list on purpose: legal words like "not", "any", "shall" can carry meaning.
STOPWORDS = frozenset(
    ["a", "an", "the", "of", "to", "in", "on", "for", "by", "with", "as", "at", "from", "is", "are", "was", "were", "be", "been", "it", "its", "this", "that", "these", "those", "or", "and", "which", "who", "whom", "such"]
)
_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokens. Numbers are kept: section numbers matter in law."""
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]


def index_text(chunk: Chunk) -> str:
    """What BM25 sees: title and chapter help match questions phrased by topic."""
    return " ".join(filter(None, [chunk.title, chunk.chapter_title, chunk.text]))


@dataclass
class Hit:
    chunk_id: str
    score: float
    rank: int


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        if not chunks:
            raise ValueError("cannot build an index from zero chunks")
        self.chunks = chunks
        self._bm25 = BM25Okapi([tokenize(index_text(c)) for c in chunks], k1=k1, b=b)

    def search(self, query: str, k: int = 10) -> list[Hit]:
        tokens = tokenize(query)
        if not tokens:
            return []
        scores = self._bm25.get_scores(tokens)
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [
            Hit(self.chunks[i].id, float(scores[i]), rank)
            for rank, i in enumerate(order, start=1)
            if scores[i] > 0
        ]


if __name__ == "__main__":
    from obiter.ingest.build import load_chunks

    chunks = load_chunks()
    by_id = {c.id: c for c in chunks}
    index = BM25Index(chunks)
    query = " ".join(sys.argv[1:]) or "punishment for cheating"
    for hit in index.search(query, k=5):
        c = by_id[hit.chunk_id]
        where = f" (p. {c.page_start})" if c.act == "SC" else ""
        print(f"{hit.rank}. {hit.chunk_id:<34} {hit.score:6.2f}  {c.title}{where}")
