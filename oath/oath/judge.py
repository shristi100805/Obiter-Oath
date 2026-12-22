"""Judge whether an answer is correct, and check the judge against human labels.

A judge compares a system's answer with the gold reference answer and gives one of three
verdicts:

    correct    states what the reference states on the point asked; extra true detail is fine
    partial    right in part, but leaves out or blurs something the question asks for
    incorrect  contradicts the reference or answers a different question

A model judge is only worth trusting once it agrees with people. ``agreement`` compares its
verdicts with human labels on the same answers (accuracy and Cohen's kappa), so a judge is
calibrated on a labelled sample before its scores are reported.

The model is any function ``prompt -> text``; Oath knows nothing about which one.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

VERDICTS = ("correct", "partial", "incorrect")

JUDGE_PROMPT = """You are grading an answer to a legal research question against a reference answer
written by an expert. Judge only whether the answer states the same law as the reference on
the point asked. Do not reward length or style. Extra detail is fine if it is true and does not
contradict the reference. Ignore citations in square brackets.

Verdicts:
- correct: gives what the reference gives on the point asked (the same rule, provision,
  holding, number or limit)
- partial: right in part, but misses or blurs something the question asks for (for example
  the offence but not the maximum sentence)
- incorrect: contradicts the reference, or answers a different question. Any wrong number,
  limit, provision or outcome on the point asked makes the answer incorrect, even if the rest
  is right: a wrong sentence length is incorrect, not partial

Question: {question}

Reference answer: {reference}

Answer to grade: {answer}

Reply with JSON only: {{"verdict": "correct" | "partial" | "incorrect", "reason": "<one sentence>"}}"""


@dataclass
class Judgement:
    verdict: str  # one of VERDICTS, or "unparsed"
    reason: str
    raw: str


def parse_judgement(raw: str) -> Judgement:
    """Read the judge's JSON; tolerate code fences and stray text around it."""
    m = re.search(r"\{.*\}", raw, re.S)
    if m:
        try:
            data = json.loads(m.group())
            verdict = str(data.get("verdict", "")).strip().lower()
            if verdict in VERDICTS:
                return Judgement(verdict, str(data.get("reason", "")).strip(), raw)
        except json.JSONDecodeError:
            pass
    return Judgement("unparsed", "", raw)


def judge(model: Callable[[str], str], question: str, reference: str, answer: str) -> Judgement:
    return parse_judgement(model(JUDGE_PROMPT.format(question=question, reference=reference, answer=answer)))


def score(verdict: str) -> float:
    """For averaging: correct 1, partial 0.5, incorrect 0."""
    return {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}[verdict]


@dataclass
class Agreement:
    n: int
    accuracy: float  # share of answers where judge and human gave the same verdict
    kappa: float  # Cohen's kappa: agreement beyond chance (1 perfect, 0 chance level)
    lenient: float  # share where the judge was more generous than the human
    confusion: dict[tuple[str, str], int]  # (human, judge) -> count

    def table(self) -> str:
        head = "human \\ judge".ljust(14) + "".join(v.rjust(11) for v in VERDICTS)
        rows = [head] + [
            h.ljust(14) + "".join(str(self.confusion.get((h, j), 0)).rjust(11) for j in VERDICTS)
            for h in VERDICTS
        ]
        rows.append(f"n={self.n}  agreement {self.accuracy:.2f}  kappa {self.kappa:.2f}  "
                    f"judge more generous {self.lenient:.2f}")
        return "\n".join(rows)


def agreement(human: Mapping[str, str], model: Mapping[str, str]) -> Agreement:
    """Compare verdicts on the answers both have labelled (keys are answer IDs)."""
    ids = sorted(i for i in human if i in model and human[i] in VERDICTS and model[i] in VERDICTS)
    if not ids:
        raise ValueError("no answers labelled by both the human and the judge")
    pairs = [(human[i], model[i]) for i in ids]
    n = len(pairs)
    observed = sum(h == j for h, j in pairs) / n
    hc, jc = Counter(h for h, _ in pairs), Counter(j for _, j in pairs)
    expected = sum(hc[v] * jc[v] for v in VERDICTS) / n**2
    kappa = 1.0 if expected == 1 else (observed - expected) / (1 - expected)
    lenient = sum(score(j) > score(h) for h, j in pairs) / n
    return Agreement(n, observed, kappa, lenient, dict(Counter(pairs)))


def correctness(verdicts: Sequence[str]) -> dict[str, float]:
    """Shares of each verdict and the mean score, over judged answers."""
    judged = [v for v in verdicts if v in VERDICTS]
    if not judged:
        return {}
    out = {v: judged.count(v) / len(judged) for v in VERDICTS}
    out["score"] = sum(score(v) for v in judged) / len(judged)
    return out
