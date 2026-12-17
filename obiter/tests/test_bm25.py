import pytest

from obiter.index.bm25 import BM25Index, tokenize
from obiter.ingest.chunk import Chunk


def chunk(id_, title, text):
    return Chunk(id=id_, act="T", section=1, title=title, text=text, page_start=1, page_end=1)


def test_tokenize_keeps_numbers_and_drops_stopwords():
    assert tokenize("Section 318 of the BNS") == ["section", "318", "bns"]


def test_search_ranks_relevant_chunk_first():
    index = BM25Index(
        [
            chunk("T-s1", "Murder", "Whoever commits murder shall be punished with death."),
            chunk("T-s2", "Cheating", "Whoever cheats shall be punished with imprisonment."),
            chunk("T-s3", "Theft", "Whoever commits theft shall be punished."),
        ]
    )
    hits = index.search("punishment for cheating", k=2)
    assert hits[0].chunk_id == "T-s2"
    assert [h.rank for h in hits] == list(range(1, len(hits) + 1))


def test_empty_query_and_empty_index():
    index = BM25Index([chunk("T-s1", "A", "text")])
    assert index.search("the of a") == []
    with pytest.raises(ValueError):
        BM25Index([])
