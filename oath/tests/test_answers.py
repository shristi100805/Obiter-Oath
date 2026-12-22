import pytest

from oath.answers import AnswerRecord, score_answers
from oath.schema import GoldItem


def _item(i, relevant):
    return GoldItem(id=i, question="q", relevant_chunk_ids=relevant, reference_answer="a",
                    category="c", split="dev")


ITEMS = [_item("a1", ["X", "Y"]), _item("a2", ["Z"]), _item("u1", [])]


def test_scores():
    r = score_answers(ITEMS, [
        AnswerRecord("a1", ["X", "W"], abstained=False, citations_ok=True),
        AnswerRecord("a2", [], abstained=True, citations_ok=True),
        AnswerRecord("u1", [], abstained=True, citations_ok=True),
    ])
    assert r.overall["abstain_correct"].mean == pytest.approx(2 / 3)
    assert r.overall["refused_unanswerable"].mean == 1.0
    assert r.overall["answered_answerable"].mean == 0.5
    assert r.overall["cites_gold"].mean == 1.0 and r.overall["cites_gold"].n == 1
    assert r.overall["citation_precision"].mean == 0.5
    assert r.counts == {"questions": 3, "answered": 1, "abstained": 2}


def test_answering_unanswerable_counts_against_and_checks_citations():
    r = score_answers(ITEMS[2:], [AnswerRecord("u1", ["X"], abstained=False, citations_ok=False)])
    assert r.overall["refused_unanswerable"].mean == 0.0
    assert r.overall["citations_valid"].mean == 0.0
    assert "cites_gold" not in r.overall


def test_missing_answers_refused():
    with pytest.raises(ValueError):
        score_answers(ITEMS, [])
