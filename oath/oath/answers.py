"""Metrics for cited answers, from what the system cited and whether it abstained.

Oath does not read the answer text here: the system under test reports, per question, the
chunk IDs its answer cites, whether it abstained, and whether its own citation check passed.
These are scored against the gold set. Judging whether the prose is *correct* needs a human
or a calibrated model judge and is not done here.

Per question:

- ``abstain_correct``: 1 when the system abstains on an unanswerable question or answers an
  answerable one; 0 otherwise. Over unanswerable questions alone this is the refusal rate.
- ``citations_valid``: 1 when every citation passed the system's check (answered questions only).
- ``cites_gold``: 1 when any cited ID is a gold passage (answerable, answered questions only).
- ``citation_precision``: share of cited IDs that are gold passages (same questions).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from oath.metrics import MetricSummary, summarise
from oath.schema import GoldItem


@dataclass
class AnswerRecord:
    item_id: str
    cited: list[str]
    abstained: bool
    citations_ok: bool


@dataclass
class AnswerReport:
    overall: dict[str, MetricSummary]
    counts: dict[str, int]
    per_item: dict[str, dict[str, float]] = field(default_factory=dict)

    def table(self) -> str:
        rows = [f"{name:<20} {s}  (n={s.n})" for name, s in self.overall.items()]
        counts = ", ".join(f"{k} {v}" for k, v in self.counts.items())
        return "\n".join(rows + [counts])


def score_answers(
    items: Sequence[GoldItem], records: Sequence[AnswerRecord], seed: int = 0
) -> AnswerReport:
    by_id = {r.item_id: r for r in records}
    missing = [i.id for i in items if i.id not in by_id]
    if missing:
        raise ValueError(f"no answer for {len(missing)} questions, e.g. {missing[:3]}")

    values: dict[str, list[float]] = {
        "abstain_correct": [], "refused_unanswerable": [], "answered_answerable": [],
        "citations_valid": [], "cites_gold": [], "citation_precision": [],
    }
    per_item: dict[str, dict[str, float]] = {}
    for item in items:
        r = by_id[item.id]
        scores: dict[str, float] = {}
        scores["abstain_correct"] = float(r.abstained != item.answerable)
        if item.answerable:
            scores["answered_answerable"] = float(not r.abstained)
        else:
            scores["refused_unanswerable"] = float(r.abstained)
        if not r.abstained:
            scores["citations_valid"] = float(r.citations_ok)
            if item.answerable:
                gold = set(item.relevant_chunk_ids)
                scores["cites_gold"] = float(bool(gold & set(r.cited)))
                scores["citation_precision"] = (
                    len([c for c in r.cited if c in gold]) / len(r.cited) if r.cited else 0.0
                )
        for name, v in scores.items():
            values[name].append(v)
        per_item[item.id] = scores

    overall = {name: summarise(v, seed=seed) for name, v in values.items() if v}
    counts = {
        "questions": len(items),
        "answered": sum(not by_id[i.id].abstained for i in items),
        "abstained": sum(by_id[i.id].abstained for i in items),
    }
    return AnswerReport(overall, counts, per_item)
