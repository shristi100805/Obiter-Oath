"""Answer a question from retrieved passages, then check every citation.

The writer is any function ``prompt -> text``, so the model is swappable and tests need no
model at all. Obiter never shows an answer whose citations fail: a failing answer is
replaced by the abstention sentence, and the check result says why.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass

from obiter.answer.cite import ABSTAIN, CheckResult, check_answer
from obiter.ingest.chunk import Chunk

Writer = Callable[[str], str]

INSTRUCTIONS = f"""You are Obiter, a research aid for Indian law. Answer the question using only the
numbered passages below. Do not use anything you know that is not in them.

Rules:
- Every sentence must cite the passage it comes from by its ID in square brackets, before
  the full stop: "... seven years [BNS-s318(4)]." That includes a closing sentence that
  applies the rule to the question; leave out any sentence you cannot cite.
- Cite only IDs that appear below. Never invent or guess an ID.
- When you quote, copy the words exactly and put them in double quotes.
- Keep it short: two to five sentences.
- If the passages do not answer the question, reply with exactly this sentence and nothing
  else: {ABSTAIN}
- This is not legal advice; do not tell the reader what to do."""


def describe(chunk: Chunk) -> str:
    """The heading a writer sees for a passage."""
    if chunk.unit == "judgment":
        bits = [chunk.title, chunk.citation, f"opinion of {chunk.opinion_by}" if chunk.opinion_by else None]
    else:
        bits = [f"{chunk.act} {chunk.unit} {chunk.section}" + (f"({chunk.subsection})" if chunk.subsection else ""),
                chunk.title]
    return " | ".join(b for b in bits if b)


def build_prompt(question: str, passages: Sequence[Chunk]) -> str:
    blocks = [f"[{c.id}] {describe(c)}\n{c.text.strip()}" for c in passages]
    return f"{INSTRUCTIONS}\n\nPassages:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}\nAnswer:"


@dataclass
class Answer:
    question: str
    text: str  # what is shown: the draft if it passed the check, otherwise ABSTAIN
    draft: str  # what the writer wrote
    retrieved: list[str]
    check: CheckResult

    @property
    def shown_draft(self) -> bool:
        return self.text == self.draft


def answer(
    question: str,
    retriever: Callable[[str, int], list[str]],
    chunks_by_id: dict[str, Chunk],
    writer: Writer,
    k: int = 8,
    corpus_ids: Collection[str] | None = None,
) -> Answer:
    ids = retriever(question, k)
    passages = [chunks_by_id[i] for i in ids]
    draft = writer(build_prompt(question, passages)).strip()
    check = check_answer(draft, {c.id: c.text for c in passages},
                         corpus_ids if corpus_ids is not None else chunks_by_id.keys())
    return Answer(question, draft if check.ok else ABSTAIN, draft, ids, check)
