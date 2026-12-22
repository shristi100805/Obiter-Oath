import json

import pytest

from obiter.eval.judge import PROBES_PATH, read_labels, write_template


def test_template_is_blind_and_labels_read_back(tmp_path):
    path = tmp_path / "labels.jsonl"
    write_template(path, [{"id": "q1", "question": "Q", "shown": "A"}], {"q1": "REF"})
    row = json.loads(path.read_text(encoding="utf-8"))
    assert row["verdict"] == "" and "judge" not in json.dumps(row)
    assert read_labels(path) == {}  # nothing filled in yet
    row["verdict"] = "Partial"
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    assert read_labels(path) == {"q1": "partial"}


def test_bad_label_is_refused(tmp_path):
    path = tmp_path / "labels.jsonl"
    path.write_text(json.dumps({"id": "q1", "verdict": "mostly right"}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_labels(path)


def test_probes_point_at_gold_questions():
    from oath.judge import VERDICTS
    from oath.schema import load_gold

    from obiter.eval.gold import GOLD_PATH

    ids = {i.id for i in load_gold(GOLD_PATH)}
    probes = [json.loads(line) for line in PROBES_PATH.read_text(encoding="utf-8").splitlines() if line]
    assert probes and all(p["id"] in ids and p["expected"] in VERDICTS for p in probes)
