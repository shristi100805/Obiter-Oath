"""Tools for writing Obiter's gold set (gold/gold.jsonl).

    python -m obiter.eval.gold check [FILE]   # validate; exit code 1 on errors
    python -m obiter.eval.gold show BNS-s318  # print the chunks whose ID starts with this
    python -m obiter.index.bm25 "words"       # find chunks to cite

``check`` runs Oath's generic checks, then Obiter's rules, then reports progress towards
the plan's targets and how many questions plain keyword search already answers (a gold
set that BM25 aces mostly measures keyword overlap).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from oath.gold import Problem, check_gold, summarize
from oath.schema import GoldItem, load_gold

from obiter.config import PROJECT_ROOT
from obiter.index.bm25 import BM25Index, tokenize

GOLD_PATH = PROJECT_ROOT / "gold" / "gold.jsonl"

CATEGORIES = {
    "statute_lookup": "which provision applies / what it says",
    "definition": "how an act defines a term",
    "case_holding": "what the Supreme Court held",
    "multi_hop": "needs two or more chunks, e.g. a section and a judgment",
    "old_to_new": "IPC section -> its BNS replacement",
    "unanswerable": "outside the corpus; the system should say it found nothing",
}
TARGETS = {"total": 100, "dev": 20, "test": 80, "unanswerable_share": (0.10, 0.15)}
BM25_DEPTH = 10


def _source(chunk_id: str) -> str:
    """'BNS-s318(1)-p1' -> 'BNS'; 'SC-2015-shreya-singhal-pg1023-1' -> the judgment."""
    m = re.match(r"(SC-\d{4}-[a-z0-9-]+?)-pg\d+-\d+$", chunk_id)
    return m.group(1) if m else chunk_id.split("-")[0]


def _suggest(cid: str, ids: list[str]) -> str:
    stem = re.sub(r"(-p\d+)$", "", cid)
    near = [i for i in ids if i.startswith(stem)][:6]
    return f" (did you mean one of {near}?)" if near else ""


def obiter_rules(items: list[GoldItem], chunks: dict) -> list[Problem]:
    problems: list[Problem] = []
    ids = list(chunks)
    for item in items:
        def add(level, msg, item=item):
            problems.append(Problem(item.id, level, msg))

        if item.category not in CATEGORIES:
            add("error", f"category {item.category!r} is not one of {sorted(CATEGORIES)}")
        if (item.category == "unanswerable") == item.answerable:
            add("error", "unanswerable questions, and only those, have no relevant_chunk_ids")
        for cid in item.relevant_chunk_ids:
            if cid not in chunks:
                add("error", f"unknown chunk ID {cid!r}{_suggest(cid, ids)}")
        known = [c for c in item.relevant_chunk_ids if c in chunks]
        sources = {_source(c) for c in known}
        if item.category == "case_holding" and not any(c.startswith("SC-") for c in known):
            add("error", "case_holding needs at least one judgment chunk (SC-...)")
        if item.category == "old_to_new" and not {"IPC", "BNS"} <= sources:
            add("error", "old_to_new needs both the IPC and the BNS chunk")
        if item.category == "multi_hop" and len(sources) < 2:
            add("warning", "multi_hop usually needs chunks from two different sources")
        # Wording copied from the source makes keyword search look better than it is.
        q = set(tokenize(item.question))
        for c in known:
            title = set(tokenize(chunks[c].title or ""))
            if len(title) >= 3 and len(title & q) / len(title) >= 0.8 and chunks[c].act != "SC":
                add("warning", f"question repeats the title of {c} ({chunks[c].title!r}); paraphrase it")
    return problems


def bm25_ranks(items: list[GoldItem], index: BM25Index) -> dict[str, int | None]:
    """Rank of the first relevant chunk in BM25's top BM25_DEPTH, per answerable item."""
    out: dict[str, int | None] = {}
    for item in items:
        if not item.answerable:
            continue
        hits = index.search(item.question, k=BM25_DEPTH)
        ranks = [h.rank for h in hits if h.chunk_id in item.relevant_chunk_ids]
        out[item.id] = min(ranks) if ranks else None
    return out


def check(path: Path = GOLD_PATH) -> int:
    from obiter.ingest.build import load_chunks

    items = load_gold(path)
    chunk_list = load_chunks()
    chunks = {c.id: c for c in chunk_list}
    problems = [p for p in check_gold(items) if "unknown chunk" not in p.message]
    problems += obiter_rules(items, chunks)
    for p in sorted(problems, key=lambda p: (p.level != "error", p.item_id)):
        print(p)

    s = summarize(items)
    lo, hi = TARGETS["unanswerable_share"]
    print(f"\n{path.name}: {s['total']} / {TARGETS['total']} questions")
    print(f"  split   dev {s['by_split'].get('dev', 0)} / {TARGETS['dev']}, "
          f"test {s['by_split'].get('test', 0)} / {TARGETS['test']}")
    print(f"  unanswerable {s['unanswerable_share']:.0%} (target {lo:.0%}-{hi:.0%})")
    for cat, meaning in CATEGORIES.items():
        print(f"  {cat:15s} {s['by_category'].get(cat, 0):3d}   {meaning}")

    if items:
        ranks = bm25_ranks(items, BM25Index(chunk_list))
        if ranks:
            top1 = sum(r == 1 for r in ranks.values())
            found = sum(r is not None for r in ranks.values())
            print(f"\nBM25 baseline on answerable items: rank 1 for {top1}/{len(ranks)}, "
                  f"top {BM25_DEPTH} for {found}/{len(ranks)}")
            if len(ranks) >= 10 and top1 / len(ranks) > 0.6:
                print("  Keyword search already answers most questions: paraphrase more.")

    errors = sum(p.level == "error" for p in problems)
    print(f"\n{errors} errors, {len(problems) - errors} warnings")
    return 1 if errors else 0


def show(prefix: str) -> int:
    from obiter.ingest.build import load_chunks

    found = [c for c in load_chunks() if c.id == prefix or c.id.startswith(prefix)]
    for c in found[:20]:
        where = f"{c.citation}, p. {c.page_start}, {c.opinion_by}" if c.act == "SC" else c.title
        print(f"=== {c.id}  [{where}]\n{c.text}\n")
    if len(found) > 20:
        print(f"... {len(found) - 20} more")
    if not found:
        print(f"no chunk ID starts with {prefix!r}")
    return 0 if found else 1


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in {"check", "show"}:
        print(__doc__)
        return 2
    if argv[0] == "show":
        return show(argv[1]) if len(argv) > 1 else 2
    return check(Path(argv[1]) if len(argv) > 1 else GOLD_PATH)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
