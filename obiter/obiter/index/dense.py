"""Dense (embedding) index over chunks, with embeddings cached on disk.

Usage: python -m obiter.index.dense "my landlord won't return my deposit"
"""

from __future__ import annotations

import hashlib
import sys
from collections.abc import Callable, Sequence

import numpy as np

from obiter.config import PROCESSED_DIR
from obiter.index.bm25 import Hit, index_text
from obiter.ingest.chunk import Chunk

DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
CACHE_DIR = PROCESSED_DIR / "cache" / "embeddings"

# Models trained with an instruction on the query side only. MiniLM reads 256 tokens
# (~1,000 characters) per chunk; bge reads 512, which matters for 2,500-character chunks.
QUERY_PREFIXES = {
    "BAAI/bge-small-en-v1.5": "Represent this sentence for searching relevant passages: ",
    "BAAI/bge-base-en-v1.5": "Represent this sentence for searching relevant passages: ",
    "BAAI/bge-large-en-v1.5": "Represent this sentence for searching relevant passages: ",
}

Encoder = Callable[[Sequence[str]], np.ndarray]


def sentence_transformer_encoder(model_name: str = DEFAULT_MODEL, query_prefix: str = "") -> tuple[Encoder, Encoder]:
    """(document encoder, query encoder). Some models want a prefix on queries only."""
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name)

    def docs(texts: Sequence[str]) -> np.ndarray:
        return model.encode(list(texts), batch_size=64, normalize_embeddings=True,
                            show_progress_bar=len(texts) > 500)

    def queries(texts: Sequence[str]) -> np.ndarray:
        return model.encode([query_prefix + t for t in texts], normalize_embeddings=True)

    return docs, queries


def _cache_key(model_name: str, texts: Sequence[str]) -> str:
    h = hashlib.sha256(model_name.encode())
    for t in texts:
        h.update(t.encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:20]


class DenseIndex:
    """Cosine-similarity search over normalised embeddings (brute force: 7k chunks is tiny)."""

    def __init__(
        self,
        chunks: list[Chunk],
        doc_encoder: Encoder,
        query_encoder: Encoder | None = None,
        model_name: str = DEFAULT_MODEL,
        cache: bool = True,
    ):
        if not chunks:
            raise ValueError("cannot build an index from zero chunks")
        self.chunks = chunks
        self._encode_query = query_encoder or doc_encoder
        texts = [index_text(c) for c in chunks]
        path = CACHE_DIR / f"{model_name.replace('/', '_')}-{_cache_key(model_name, texts)}.npy"
        if cache and path.exists():
            self.matrix = np.load(path)
        else:
            self.matrix = np.asarray(doc_encoder(texts), dtype=np.float32)
            if cache:
                path.parent.mkdir(parents=True, exist_ok=True)
                np.save(path, self.matrix)

    @classmethod
    def from_model(cls, chunks: list[Chunk], model_name: str = DEFAULT_MODEL, query_prefix: str | None = None) -> "DenseIndex":
        if query_prefix is None:
            query_prefix = QUERY_PREFIXES.get(model_name, "")
        docs, queries = sentence_transformer_encoder(model_name, query_prefix)
        return cls(chunks, docs, queries, model_name)

    def search(self, query: str, k: int = 10) -> list[Hit]:
        if not query.strip():
            return []
        q = np.asarray(self._encode_query([query]), dtype=np.float32)[0]
        scores = self.matrix @ q
        top = np.argpartition(-scores, min(k, len(scores) - 1))[:k]
        top = top[np.argsort(-scores[top])]
        return [Hit(self.chunks[i].id, float(scores[i]), r) for r, i in enumerate(top, start=1)]


if __name__ == "__main__":
    from obiter.ingest.build import load_chunks

    chunks = load_chunks()
    by_id = {c.id: c for c in chunks}
    index = DenseIndex.from_model(chunks)
    for hit in index.search(" ".join(sys.argv[1:]) or "punishment for cheating", k=5):
        c = by_id[hit.chunk_id]
        print(f"{hit.rank}. {hit.chunk_id:<34} {hit.score:6.3f}  {c.title}")
