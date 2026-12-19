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
