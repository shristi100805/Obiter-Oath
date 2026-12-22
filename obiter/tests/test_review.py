import json

from obiter.eval import review
from obiter.ingest.chunk import Chunk


def setup(tmp_path, monkeypatch):
    gold = tmp_path / "gold.jsonl"
    rows = [
        {"id": "q1", "category": "case_holding", "split": "dev", "question": "Q1?",
         "relevant_chunk_ids": ["A"], "reference_answer": "A1.", "notes": "draft"},
        {"id": "q2", "category": "definition", "split": "test", "question": "Q2?",
         "relevant_chunk_ids": ["B"], "reference_answer": "A2.", "notes": "draft"},
    ]
    gold.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    monkeypatch.setattr(review, "GOLD_PATH", gold)
    chunks = [Chunk(id=i, act="T", section="1", text="t") for i in "ABC"]
    monkeypatch.setattr(review, "load_chunks", lambda: chunks)
    return gold


def decide(tmp_path, decisions):
    path = tmp_path / "d.json"
    path.write_text(json.dumps(decisions), encoding="utf-8")
    return path


def test_apply_adds_removes_and_records_reviewer(tmp_path, monkeypatch):
    gold = setup(tmp_path, monkeypatch)
    d = decide(tmp_path, [
        {"id": "q1", "verdict": "edit", "add": ["C"], "remove": ["A"], "note": "C states it", "reviewer": "R"},
        {"id": "q2", "verdict": "rewrite", "add": [], "remove": [], "note": "unclear"},
    ])
    assert review.apply(d, reviewer="Default", dry_run=False) == 0
    out = {r["id"]: r for r in map(json.loads, gold.read_text(encoding="utf-8").splitlines())}
    assert out["q1"]["relevant_chunk_ids"] == ["C"]
    assert out["q1"]["notes"].startswith("Reviewed by R on ") and out["q1"]["notes"].endswith(": C states it")
    assert "Default" in out["q2"]["notes"] and "NEEDS REWRITE: unclear" in out["q2"]["notes"]


def test_apply_writes_nothing_on_any_error(tmp_path, monkeypatch):
    gold = setup(tmp_path, monkeypatch)
    before = gold.read_text(encoding="utf-8")
    d = decide(tmp_path, [
        {"id": "q1", "verdict": "ok", "add": [], "remove": []},
        {"id": "q2", "verdict": "ok", "add": ["ZZZ"], "remove": []},
    ])
    assert review.apply(d, reviewer=None, dry_run=False) == 1
    assert gold.read_text(encoding="utf-8") == before


def test_dry_run_writes_nothing(tmp_path, monkeypatch):
    gold = setup(tmp_path, monkeypatch)
    before = gold.read_text(encoding="utf-8")
    d = decide(tmp_path, [{"id": "q1", "verdict": "ok", "add": [], "remove": []}])
    assert review.apply(d, reviewer="R", dry_run=True) == 0
    assert gold.read_text(encoding="utf-8") == before
