import math

import pytest

from oath.metrics import (
    bootstrap_ci,
    evaluate_retrieval,
    hit_at_k,
    ndcg_at_k,
    paired_difference,
    recall_at_k,
    reciprocal_rank,
)
from oath.schema import GoldItem


def item(id_, relevant, category="statute_lookup"):
    return GoldItem(
        id=id_, question=f"q {id_}", relevant_chunk_ids=relevant,
        reference_answer="Yes.", category=category, split="dev",
    )


def test_basic_metrics():
    ranked = ["a", "b", "c", "d"]
    assert hit_at_k(ranked, {"c"}, 2) == 0 and hit_at_k(ranked, {"c"}, 3) == 1
    assert recall_at_k(ranked, {"a", "d", "z"}, 4) == pytest.approx(2 / 3)
    assert reciprocal_rank(ranked, {"c"}) == pytest.approx(1 / 3)
    assert reciprocal_rank(ranked, {"zz"}) == 0


def test_ndcg_perfect_and_worse():
    assert ndcg_at_k(["a", "b", "x"], {"a", "b"}, 3) == pytest.approx(1.0)
    assert ndcg_at_k(["x", "a", "b"], {"a", "b"}, 3) < 1.0
    assert ndcg_at_k(["x"], set(), 3) == 0.0


def test_bootstrap_ci_brackets_mean_and_handles_constant():
    low, high = bootstrap_ci([1, 0, 1, 1, 0, 1, 1, 1], seed=1)
    assert low <= 0.75 <= high
    assert bootstrap_ci([1.0] * 5) == (1.0, 1.0)
    assert math.isnan(bootstrap_ci([])[0])


def test_evaluate_skips_unanswerable_and_lists_failures():
    items = [item("1", ["a"]), item("2", ["b"], "definition"), item("3", [], "unanswerable")]
    ranking = {"q 1": ["a", "x"], "q 2": ["x", "y"]}
    report = evaluate_retrieval(lambda q, k: ranking[q][:k], items, ks=(1, 2))
    assert report.overall["hit@1"].mean == 0.5
    assert report.overall["hit@1"].n == 2
    assert report.n_unanswerable == 1
    assert report.failures == [("2", "q 2")]
    assert set(report.by_category) == {"statute_lookup", "definition"}
    assert "ALL" in report.table()


def test_group_hit_counts_right_document_wrong_passage():
    items = [item("1", ["docA-p3"])]
    report = evaluate_retrieval(
        lambda q, k: ["docA-p1", "docB-p1"][:k], items, ks=(1,), group=lambda c: c.split("-")[0]
    )
    assert report.overall["hit@1"].mean == 0
    assert report.overall["group_hit@1"].mean == 1
    assert report.scores("hit@1") == [0.0]


def test_paired_difference_detects_improvement():
    a = [0, 0, 1, 0, 0, 1, 0, 0] * 5
    b = [1, 0, 1, 1, 0, 1, 1, 0] * 5
    mean, low, high = paired_difference(a, b)
    assert mean > 0 and low > 0
    with pytest.raises(ValueError):
        paired_difference([1], [1, 0])
