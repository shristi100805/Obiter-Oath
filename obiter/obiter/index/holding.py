"""Put the pages that state a court's holding above argument and background pages.

A judgment's holding is usually in the operative "Order of the Court" or in the last pages of
an opinion, where the judge summarises the conclusions; the opening pages recite facts and
counsel's arguments, which share the question's words but are not the answer. ``holding_prior``
scores each judgment chunk from that structure alone (no text cues), and ``HoldingReorder``
re-sorts only the judgment chunks among the positions they already hold, so statute sections
keep their ranks.
"""

from __future__ import annotations

from collections import defaultdict

from obiter.index.bm25 import Hit
from obiter.index.hybrid import Searcher
from obiter.ingest.chunk import Chunk

ORDER_OF_THE_COURT = "order of the court"


def holding_prior(chunks: list[Chunk]) -> dict[str, float]:
    """Judgment chunk ID -> 0..1: where the chunk sits in its opinion (1 = last page).
    Chunks of the Order of the Court score 1. Statute chunks are left out."""
    spans: dict[tuple, list[int]] = defaultdict(list)
    for c in chunks:
        if c.act == "SC" and c.page_start is not None:
            spans[(c.doc, c.opinion_by)].append(c.page_start)
    prior: dict[str, float] = {}
    for c in chunks:
        if c.act != "SC" or c.page_start is None:
            continue
        if (c.opinion_by or "").strip().lower() == ORDER_OF_THE_COURT:
            prior[c.id] = 1.0
            continue
        pages = spans[(c.doc, c.opinion_by)]
        first, last = min(pages), max(pages)
        prior[c.id] = (c.page_start - first) / (last - first) if last > first else 1.0
    return prior


class HoldingReorder:
    """Wrap a searcher: judgment hits are re-sorted by score + weight * prior within the slots
    judgment hits already occupy among the top ``depth`` results."""

    def __init__(self, inner: Searcher, chunks: list[Chunk], weight: float = 0.5, depth: int = 30):
        self.inner, self.weight, self.depth = inner, weight, depth
        self.prior = holding_prior(chunks)

    def search(self, query: str, k: int = 10) -> list[Hit]:
        hits = self.inner.search(query, k=max(k, self.depth))
        slots = [i for i, h in enumerate(hits) if h.chunk_id in self.prior]
        judged = sorted(
            (hits[i] for i in slots),
            key=lambda h: -(h.score + self.weight * self.prior[h.chunk_id]),
        )
        out = list(hits)
        for i, h in zip(slots, judged):
            out[i] = h
        return [Hit(h.chunk_id, h.score, r) for r, h in enumerate(out[:k], start=1)]
