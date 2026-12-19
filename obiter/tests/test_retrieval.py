import numpy as np

from obiter.index.bm25 import Hit
from obiter.index.dense import DenseIndex
from obiter.index.hybrid import HybridIndex, rrf
from obiter.index.rerank import Reranker
from obiter.ingest.chunk import Chunk


def chunk(id_, text):
    return Chunk(id=id_, act="T", section="1", title=id_, text=text)


def hits(*ids):
    return [Hit(i, 1.0, r) for r, i in enumerate(ids, start=1)]


def test_rrf_rewards_agreement_between_rankings():
    fused = rrf([hits("a", "b", "c"), hits("d", "b", "e")])
    assert fused[0].chunk_id == "b"  # in both lists
    assert [h.rank for h in fused] == [1, 2, 3, 4, 5]


def test_rrf_weights():
    fused = rrf([hits("a"), hits("b")], weights=[1.0, 3.0])
    assert fused[0].chunk_id == "b"


class Fixed:
    def __init__(self, *ids):
        self.ids = ids

    def search(self, query, k=10):
        return hits(*self.ids)[:k]


def test_hybrid_merges_searchers():
    h = HybridIndex([Fixed("a", "b"), Fixed("b", "c")])
    assert h.search("q", k=1)[0].chunk_id == "b"


def toy_encoder(texts):
    vocab = ["cheat", "theft", "murder"]
    vecs = np.array([[t.lower().count(w) for w in vocab] for t in texts], dtype=np.float32)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    return vecs / np.where(norms == 0, 1, norms)


def test_dense_index_ranks_by_cosine(tmp_path, monkeypatch):
    monkeypatch.setattr("obiter.index.dense.CACHE_DIR", tmp_path)
    chunks = [chunk("T-1", "murder"), chunk("T-2", "cheat cheat"), chunk("T-3", "theft")]
    index = DenseIndex(chunks, toy_encoder, model_name="toy")
    assert index.search("cheat", k=2)[0].chunk_id == "T-2"
    assert list(tmp_path.glob("toy-*.npy"))  # cached
    again = DenseIndex(chunks, lambda t: 1 / 0, toy_encoder, model_name="toy")  # from cache
    assert again.search("theft", k=1)[0].chunk_id == "T-3"
    assert index.search("   ") == []


def test_reranker_reorders_candidates():
    chunks = [chunk("T-1", "alpha"), chunk("T-2", "beta")]
    first = Fixed("T-1", "T-2")
    rr = Reranker(first, chunks, lambda pairs: [1.0 if "beta" in t else 0.0 for _, t in pairs])
    out = rr.search("q", k=2)
    assert [h.chunk_id for h in out] == ["T-2", "T-1"]
    assert [h.rank for h in out] == [1, 2]


def sc_chunk(id_, page, opinion_by):
    return Chunk(id=id_, act="SC", unit="judgment", section=None, title="X v. Y", text="t",
                 page_start=page, page_end=page, doc="SC-2000-x", opinion_by=opinion_by)


def test_holding_prior_scores_opinion_end_and_order_of_court():
    from obiter.index.holding import holding_prior

    chunks = [sc_chunk("a", 10, "A, J."), sc_chunk("b", 15, "A, J."), sc_chunk("c", 20, "A, J."),
              sc_chunk("d", 21, "Order of the Court"), chunk("T-s1", "statute")]
    prior = holding_prior(chunks)
    assert prior["a"] == 0 and prior["b"] == 0.5 and prior["c"] == 1 and prior["d"] == 1
    assert "T-s1" not in prior


def test_holding_reorder_moves_judgment_pages_only_within_their_slots():
    from obiter.index.holding import HoldingReorder

    chunks = [sc_chunk("early", 10, "A, J."), sc_chunk("late", 20, "A, J."), chunk("T-s1", "s")]

    class Scored:
        def search(self, q, k=10):
            return [Hit("early", 0.9, 1), Hit("T-s1", 0.8, 2), Hit("late", 0.7, 3)][:k]

    out = HoldingReorder(Scored(), chunks, weight=0.5).search("q", k=3)
    assert [h.chunk_id for h in out] == ["late", "T-s1", "early"]  # statute keeps rank 2
    assert [h.rank for h in out] == [1, 2, 3]
    assert [h.chunk_id for h in HoldingReorder(Scored(), chunks, weight=0.0).search("q", 3)] == [
        "early", "T-s1", "late"]
