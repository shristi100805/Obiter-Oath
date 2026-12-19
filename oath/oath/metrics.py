"""Retrieval metrics and bootstrap confidence intervals.

A retriever is any function ``(question, k) -> list of chunk IDs, best first``. Metrics are
computed per question and then averaged, so they can be bootstrapped over questions.
Only answerable questions have relevance judgments; unanswerable ones are scored by
``abstention`` instead.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from oath.schema import GoldItem

Retriever = Callable[[str, int], list[str]]


def hit_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """1 if any relevant chunk is in the top k."""
    return float(any(c in relevant for c in ranked[:k]))


def recall_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """Share of the relevant chunks found in the top k (matters for multi-chunk answers)."""
    return len(relevant & set(ranked[:k])) / len(relevant) if relevant else 0.0


def reciprocal_rank(ranked: Sequence[str], relevant: set[str], k: int | None = None) -> float:
    for rank, c in enumerate(ranked[:k], start=1):
        if c in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """Binary-relevance nDCG: rewards putting every relevant chunk near the top."""
    dcg = sum(1 / math.log2(i + 1) for i, c in enumerate(ranked[:k], start=1) if c in relevant)
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(len(relevant), k) + 1))
    return dcg / ideal if ideal else 0.0


def bootstrap_ci(
    values: Sequence[float], n: int = 2000, alpha: float = 0.05, seed: int = 0
) -> tuple[float, float]:
    """Percentile bootstrap interval for the mean. Wide intervals mean too few questions."""
    if not values:
        return (math.nan, math.nan)
    rng = random.Random(seed)
    m = len(values)
    means = sorted(sum(values[rng.randrange(m)] for _ in range(m)) / m for _ in range(n))
    return means[int(n * alpha / 2)], means[min(n - 1, int(n * (1 - alpha / 2)))]


@dataclass
class MetricSummary:
    mean: float
    low: float
    high: float
    n: int

    def __str__(self) -> str:
        return f"{self.mean:.3f} [{self.low:.3f}, {self.high:.3f}]"


def summarise(values: Sequence[float], seed: int = 0) -> MetricSummary:
    low, high = bootstrap_ci(values, seed=seed)
    mean = sum(values) / len(values) if values else math.nan
    return MetricSummary(mean, low, high, len(values))


def per_question(
    ranked: Sequence[str],
    relevant: set[str],
    ks: Sequence[int],
    group: Callable[[str], str] | None = None,
) -> dict[str, float]:
    """Chunk-level metrics, plus ``group_hit@k`` when ``group`` maps a chunk ID to its
    document: it tells "found the right document, wrong passage" apart from a full miss."""
    out = {"mrr": reciprocal_rank(ranked, relevant, max(ks))}
    for k in ks:
        out[f"hit@{k}"] = hit_at_k(ranked, relevant, k)
        out[f"recall@{k}"] = recall_at_k(ranked, relevant, k)
        out[f"ndcg@{k}"] = ndcg_at_k(ranked, relevant, k)
    if group is not None:
        docs = {group(c) for c in relevant}
        grouped = [group(c) for c in ranked]
        for k in ks:
            out[f"group_hit@{k}"] = hit_at_k(grouped, docs, k)
    return out


@dataclass
class RetrievalReport:
    overall: dict[str, MetricSummary]
    by_category: dict[str, dict[str, MetricSummary]]
    failures: list[tuple[str, str]]  # (item id, question) with no relevant chunk in top-k
    n_unanswerable: int
    per_item: dict[str, dict[str, float]] = field(default_factory=dict)  # for paired tests

    def scores(self, metric: str) -> list[float]:
        """One metric per question, in gold-set order: pass two of these to paired_difference."""
        return [s[metric] for s in self.per_item.values()]

    def table(self, metrics: Sequence[str] | None = None) -> str:
        names = list(metrics or self.overall)
        lines = [f"{'':16s}" + "".join(f"{m:>26s}" for m in names)]
        rows = {"ALL": self.overall, **self.by_category}
        for label, row in rows.items():
            n = next(iter(row.values())).n
            lines.append(
                f"{label[:12]:12s}{n:>4d}" + "".join(f"{str(row[m]):>26s}" for m in names)
            )
        return "\n".join(lines)


def evaluate_retrieval(
    retriever: Retriever,
    items: Sequence[GoldItem],
    ks: Sequence[int] = (1, 5, 10),
    seed: int = 0,
    group: Callable[[str], str] | None = None,
) -> RetrievalReport:
    """Run a retriever over a gold set and score it. Unanswerable items are skipped here."""
    depth = max(ks)
    rows: list[tuple[GoldItem, dict[str, float]]] = []
    failures = []
    for item in items:
        if not item.answerable:
            continue
        ranked = retriever(item.question, depth)
        scores = per_question(ranked, set(item.relevant_chunk_ids), ks, group)
        rows.append((item, scores))
        if scores[f"hit@{depth}"] == 0:
            failures.append((item.id, item.question))

    def aggregate(subset: list[dict[str, float]]) -> dict[str, MetricSummary]:
        return {m: summarise([s[m] for s in subset], seed) for m in subset[0]}

    overall = aggregate([s for _, s in rows]) if rows else {}
    cats = sorted({i.category for i, _ in rows})
    by_cat = {c: aggregate([s for i, s in rows if i.category == c]) for c in cats}
    return RetrievalReport(
        overall, by_cat, failures, sum(not i.answerable for i in items),
        per_item={i.id: s for i, s in rows},
    )


def paired_difference(
    a: Sequence[float], b: Sequence[float], n: int = 2000, seed: int = 0
) -> tuple[float, float, float]:
    """Mean of (b - a) per question with a bootstrap interval: did system b really beat a?"""
    if len(a) != len(b):
        raise ValueError("paired scores need the same questions")
    diffs = [y - x for x, y in zip(a, b)]
    low, high = bootstrap_ci(diffs, n=n, seed=seed)
    return sum(diffs) / len(diffs), low, high
