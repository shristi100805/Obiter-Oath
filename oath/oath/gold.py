"""Checks on a gold set that hold for any system under test.

Systems add their own rules (allowed categories, ID formats) on top; see Obiter's
``obiter.eval.gold`` for an example.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from oath.schema import GoldItem

Level = Literal["error", "warning"]


@dataclass(frozen=True)
class Problem:
    item_id: str
    level: Level
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper():7s} {self.item_id}: {self.message}"


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


_ABBREVIATIONS = {"v", "vs", "no", "nos", "s", "ss", "art", "arts", "dr", "mr", "mrs", "ms",
                  "retd", "ltd", "co", "j", "jj", "cj", "ors", "anr", "etc", "e.g", "i.e", "para"}
_SENTENCE_END = re.compile(r"([\w.]*)[.!?](?=\s+[\"'“(A-Z0-9]|\s*$)")


def count_sentences(text: str) -> int:
    """Sentence ends, not counting abbreviations and initials ("K.S.", "v.", "s.")."""
    n = 0
    for m in _SENTENCE_END.finditer(text.strip()):
        word = m.group(1).lower().rstrip(".")
        if len(word.replace(".", "")) == 1 or word in _ABBREVIATIONS or "." in word:
            continue
        n += 1
    return n


def check_gold(items: list[GoldItem], known_ids: Iterable[str] | None = None) -> list[Problem]:
    """Problems any gold set can have: duplicates, empty fields, unknown chunk IDs."""
    problems: list[Problem] = []
    known = set(known_ids) if known_ids is not None else None
    for item_id, n in Counter(i.id for i in items).items():
        if n > 1:
            problems.append(Problem(item_id, "error", f"id used {n} times"))
    by_question: dict[str, str] = {}
    for item in items:
        q = _norm(item.question)
        if not q:
            problems.append(Problem(item.id, "error", "empty question"))
        elif q in by_question:
            problems.append(Problem(item.id, "error", f"same question as {by_question[q]}"))
        else:
            by_question[q] = item.id
        if not item.reference_answer.strip():
            problems.append(Problem(item.id, "error", "empty reference_answer"))
        sentences = count_sentences(item.reference_answer)
        if not 1 <= sentences <= 5:
            problems.append(
                Problem(item.id, "warning", f"reference_answer has {sentences} sentences; aim for 2-4")
            )
        dupes = [c for c, n in Counter(item.relevant_chunk_ids).items() if n > 1]
        if dupes:
            problems.append(Problem(item.id, "error", f"chunk IDs listed twice: {dupes}"))
        if known is not None:
            for cid in item.relevant_chunk_ids:
                if cid not in known:
                    problems.append(Problem(item.id, "error", f"unknown chunk ID {cid!r}"))
    return problems


def summarize(items: list[GoldItem]) -> dict:
    """Counts a gold set's author wants to watch while writing it."""
    return {
        "total": len(items),
        "by_split": dict(Counter(i.split for i in items)),
        "by_category": dict(Counter(i.category for i in items)),
        "unanswerable_share": (
            round(sum(not i.answerable for i in items) / len(items), 3) if items else 0.0
        ),
    }
