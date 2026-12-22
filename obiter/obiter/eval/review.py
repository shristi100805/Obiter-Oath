"""Human review of the gold set.

    python -m obiter.eval.review export OUT.json     # data for the review page
    python -m obiter.eval.review apply DECISIONS.json [--reviewer NAME] [--dry-run]

``export`` runs the current best retriever (dense + rerank + holding reorder) on every gold
question and writes, per question, its gold passages and the top passages retrieval found,
with the text of each. Reviewers mark which gold passages are wrong and which retrieved
ones are also correct; the review page stores those decisions.

``apply`` takes those decisions (a JSON list of
``{"id", "verdict", "add", "remove", "note", "reviewer"}``) and updates gold.jsonl: it adds
and removes chunk IDs and replaces each reviewed item's ``notes``. Verdict "rewrite" keeps
the item as it is and records why it must be rewritten; it is not fixed automatically.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from oath.schema import load_gold

from obiter.config import PROCESSED_DIR
from obiter.eval.gold import GOLD_PATH
from obiter.ingest.build import load_chunks

SHOW = 8  # retrieved passages shown per question
CACHE = PROCESSED_DIR / "cache" / "review_candidates.json"
VERDICTS = {"ok", "edit", "rewrite"}


def _retrieve(questions: list[str], chunks) -> dict[str, list[tuple[str, float]]]:
    """Top 30 of dense + rerank + holding per question, cached by question text."""
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    todo = [q for q in questions if q not in cache]
    if todo:
        from obiter.index.dense import DenseIndex
        from obiter.index.holding import HoldingReorder
        from obiter.index.rerank import Reranker, cross_encoder_scorer

        system = HoldingReorder(
            Reranker(DenseIndex.from_model(chunks), chunks, cross_encoder_scorer()), chunks
        )
        for n, q in enumerate(todo, start=1):
            cache[q] = [(h.chunk_id, round(h.score, 4)) for h in system.search(q, k=30)]
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(cache), encoding="utf-8")  # resumable
            print(f"retrieved {n}/{len(todo)}", file=sys.stderr, flush=True)
    return cache


def _chunk_view(c) -> dict:
    if c.act == "SC":
        where = f"{c.citation}, p. {c.page_start}" + (f" · {c.opinion_by}" if c.opinion_by else "")
    else:
        where = c.chapter_title or ""
    return {"title": c.title or c.id, "where": where, "text": c.text}


def export(out: Path) -> int:
    items = load_gold(GOLD_PATH)
    chunks = load_chunks()
    by_id = {c.id: c for c in chunks}
    ranked = _retrieve([i.question for i in items], chunks)
    used: set[str] = set()
    rows = []
    for item in items:
        top = [cid for cid, _ in ranked[item.question]]
        shown = top[:SHOW] + [g for g in item.relevant_chunk_ids if g not in top[:SHOW]]
        used.update(shown)
        rows.append({
            "id": item.id, "category": item.category, "split": item.split,
            "question": item.question, "answer": item.reference_answer,
            "gold": item.relevant_chunk_ids,
            "found": [{"id": cid, "rank": top.index(cid) + 1 if cid in top else None}
                      for cid in shown],
        })
    data = {
        "generated": date.today().isoformat(),
        "system": "dense (all-MiniLM-L6-v2) + bge-reranker-base (30) + holding reorder",
        "items": rows,
        "chunks": {cid: _chunk_view(by_id[cid]) for cid in sorted(used)},
    }
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out} ({len(rows)} questions, {len(used)} passages)")
    return 0


def apply(decisions_path: Path, reviewer: str | None, dry_run: bool) -> int:
    decisions = json.loads(decisions_path.read_text(encoding="utf-8"))
    known = {c.id for c in load_chunks()}
    lines = GOLD_PATH.read_text(encoding="utf-8").splitlines()
    items = {json.loads(line)["id"]: json.loads(line) for line in lines if line.strip()}
    errors, changed = [], 0
    for d in decisions:
        item = items.get(d.get("id"))
        if item is None:
            errors.append(f"unknown question id {d.get('id')!r}")
            continue
        if d.get("verdict") not in VERDICTS:
            errors.append(f"{item['id']}: verdict must be one of {sorted(VERDICTS)}")
            continue
        bad = [c for c in d.get("add", []) + d.get("remove", []) if c not in known]
        if bad:
            errors.append(f"{item['id']}: unknown chunk IDs {bad}")
            continue
        ids = [c for c in item["relevant_chunk_ids"] if c not in set(d.get("remove", []))]
        ids += [c for c in d.get("add", []) if c not in ids]
        who = d.get("reviewer") or reviewer or "a reviewer"
        note = f"Reviewed by {who} on {date.today().isoformat()}"
        if d["verdict"] == "rewrite":
            note += ": NEEDS REWRITE"
        if d.get("note", "").strip():
            note += f": {d['note'].strip()}"
        if ids != item["relevant_chunk_ids"] or note != item.get("notes"):
            changed += 1
            added, removed = set(ids) - set(item["relevant_chunk_ids"]), set(item["relevant_chunk_ids"]) - set(ids)
            print(f"{item['id']}: {d['verdict']}" + (f" +{sorted(added)}" if added else "")
                  + (f" -{sorted(removed)}" if removed else ""))
        item["relevant_chunk_ids"], item["notes"] = ids, note
    for e in errors:
        print("ERROR", e)
    if errors:
        print("nothing written")
        return 1
    if not dry_run:
        GOLD_PATH.write_text(
            "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items.values()),
            encoding="utf-8",
        )
    print(f"{changed} items changed" + (" (dry run, nothing written)" if dry_run else ""))
    return 0


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("out", type=Path)
    a = sub.add_parser("apply")
    a.add_argument("decisions", type=Path)
    a.add_argument("--reviewer")
    a.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    if args.cmd == "export":
        return export(args.out)
    return apply(args.decisions, args.reviewer, args.dry_run)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
