"""Data formats shared by every system Oath evaluates.

A gold set is a JSONL file of GoldItem records. Oath knows nothing about law: chunk IDs
are opaque strings defined by the system under test.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Split = Literal["dev", "test"]


class GoldItem(BaseModel):
    id: str
    question: str
    relevant_chunk_ids: list[str] = Field(
        default_factory=list, description="Empty for unanswerable questions"
    )
    reference_answer: str
    category: str
    split: Split
    notes: str | None = None  # for the author and reviewers; never shown to the system

    @property
    def answerable(self) -> bool:
        return bool(self.relevant_chunk_ids)


def load_gold(path) -> list[GoldItem]:
    with open(path, encoding="utf-8") as f:
        return [GoldItem.model_validate_json(line) for line in f if line.strip()]
