import pytest

from oath.judge import agreement, correctness, judge, parse_judgement


def test_parse_tolerates_fences_and_rejects_junk():
    j = parse_judgement('```json\n{"verdict": "Partial", "reason": "No sentence given."}\n```')
    assert j.verdict == "partial" and j.reason == "No sentence given."
    assert parse_judgement("looks right to me").verdict == "unparsed"
    assert parse_judgement('{"verdict": "great"}').verdict == "unparsed"


def test_judge_fills_the_prompt():
    seen = []

    def model(prompt):
        seen.append(prompt)
        return '{"verdict": "correct", "reason": "ok"}'

    assert judge(model, "Q?", "REF", "ANS").verdict == "correct"
    assert "Q?" in seen[0] and "REF" in seen[0] and "ANS" in seen[0]


def test_agreement_counts_and_kappa():
    human = {"a": "correct", "b": "incorrect", "c": "partial", "d": "correct", "x": "correct"}
    model = {"a": "correct", "b": "correct", "c": "partial", "d": "correct", "y": "correct"}
    a = agreement(human, model)
    assert a.n == 4 and a.accuracy == 0.75
    assert a.lenient == 0.25  # judge said correct where the human said incorrect
    assert a.confusion[("incorrect", "correct")] == 1
    assert 0 < a.kappa < 1


def test_perfect_agreement_is_kappa_one():
    labels = {"a": "correct", "b": "incorrect"}
    assert agreement(labels, labels).kappa == pytest.approx(1.0)


def test_correctness_ignores_unparsed():
    c = correctness(["correct", "partial", "unparsed", "incorrect"])
    assert c["correct"] == pytest.approx(1 / 3) and c["score"] == pytest.approx(0.5)
