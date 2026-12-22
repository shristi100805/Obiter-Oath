"""Cross-encoder reranker: rescore the first-stage candidates by reading query and chunk together."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from obiter.index.bm25 import Hit, index_text
from obiter.index.hybrid import Searcher
from obiter.ingest.chunk import Chunk

# Best on dev so far (MRR 0.38 vs 0.29 for cross-encoder/ms-marco-MiniLM-L-6-v2, after dense
# retrieval); slower on CPU. No open reranker trained on Indian legal text was found.
DEFAULT_RERANKER = "BAAI/bge-reranker-base"

PairScorer = Callable[[Sequence[tuple[str, str]]], Sequence[float]]


def cross_encoder_scorer(model_name: str = DEFAULT_RERANKER) -> PairScorer:
    from sentence_transformers import CrossEncoder

    model = CrossEncoder(model_name, max_length=512)
    return lambda pairs: model.predict(list(pairs), batch_size=16)


class Reranker:
    # 30 candidates on purpose: on dev, reranking dense's top 50 or 100 lowered MRR (0.375 ->
    # 0.32 / 0.28) although it holds more gold passages; the reranker then promotes
    # plausible pages that dense ranked low. Fusing dense and reranker ranks did not fix it.
    def __init__(self, first_stage: Searcher, chunks: list[Chunk], scorer: PairScorer, candidates: int = 30):
        self.first_stage, self.scorer, self.candidates = first_stage, scorer, candidates
        self._text = {c.id: index_text(c) for c in chunks}

    def search(self, query: str, k: int = 10) -> list[Hit]:
        cands = self.first_stage.search(query, k=max(self.candidates, k))
        if not cands:
            return []
        scores = self.scorer([(query, self._text[h.chunk_id]) for h in cands])
        order = sorted(zip(cands, scores), key=lambda p: -float(p[1]))[:k]
        return [Hit(h.chunk_id, float(s), r) for r, (h, s) in enumerate(order, start=1)]
