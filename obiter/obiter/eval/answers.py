"""Write answers for the gold questions with a model, check their citations and score them.

    python -m obiter.eval.answers                          # dev split, Gemini default model
    python -m obiter.eval.answers --model gemini-3.8-flash
    python -m obiter.eval.answers --split test             # use sparingly
    python -m obiter.eval.answers --patient 120            # keep retrying a busy model up to 2 hours

Retrieval is dense + rerank + holding (the best system on dev), cached by question text.
Model replies are cached by model and prompt, so re-running only scores again. Each run
writes one JSON line per question to data/processed/answers/<model>-<split>.jsonl.

Two views are scored:
  shown  what a reader sees: a draft that fails the citation check is replaced by abstention
  draft  what the model wrote: how often its own citations hold up
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys

from oath.answers import AnswerRecord, score_answers
from oath.schema import load_gold

from obiter.answer.cite import ABSTAIN
from obiter.answer.pipeline import answer
from obiter.config import PROCESSED_DIR
from obiter.eval.gold import GOLD_PATH
from obiter.eval.review import _retrieve
from obiter.ingest.build import load_chunks

OUT_DIR = PROCESSED_DIR / "answers"
REPLY_CACHE = PROCESSED_DIR / "cache" / "replies.json"


def cached(writer, model: str):
    """Wrap a writer so each (model, prompt) is asked once, across runs."""
    cache = json.loads(REPLY_CACHE.read_text(encoding="utf-8")) if REPLY_CACHE.exists() else {}

    def write(prompt: str) -> str:
        key = hashlib.sha256(f"{model}\n{prompt}".encode()).hexdigest()[:24]
        if key not in cache:
            cache[key] = writer(prompt)
            REPLY_CACHE.parent.mkdir(parents=True, exist_ok=True)
            REPLY_CACHE.write_text(json.dumps(cache), encoding="utf-8")
        return cache[key]

    return write


def main(argv: list[str] | None = None) -> int:
    from obiter.answer.writers import GEMINI_MODEL, GaveUp, gemini_writer

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    p.add_argument("--model", default=GEMINI_MODEL)
    p.add_argument("--k", type=int, default=8, help="passages given to the writer")
    p.add_argument("--pause", type=float, default=4.0,
                   help="seconds before each model call (free-tier rate limits)")
    p.add_argument("--patient", type=float, metavar="MINUTES",
                   help="when the model is busy, keep retrying (waits up to 5 minutes each) for up "
                        "to this many minutes in all; finished answers are cached, so a re-run resumes")
    args = p.parse_args(argv)

    items = [i for i in load_gold(GOLD_PATH) if args.split == "all" or i.split == args.split]
    chunks = load_chunks()
    by_id = {c.id: c for c in chunks}
    ranked = _retrieve([i.question for i in items], chunks)
    writer = cached(gemini_writer(args.model, pause=args.pause,
                                  patience_s=args.patient * 60 if args.patient else None), args.model)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"{args.model}-{args.split}.jsonl"
    shown, drafts, problems = [], [], collections.Counter()
    with open(out_path, "w", encoding="utf-8") as out:
        for n, item in enumerate(items, start=1):
            retriever = lambda q, k, item=item: [c for c, _ in ranked[item.question][:k]]  # noqa: E731
            try:
                a = answer(item.question, retriever, by_id, writer, k=args.k)
            except GaveUp as e:
                print(f"\nStopped at {item.id} ({n}/{len(items)}): {e}\n"
                      f"{n - 1} answers are cached; run the same command again to resume.",
                      file=sys.stderr)
                return 2
            model_abstained = a.check.abstained
            problems.update(i.problem for i in a.check.issues)
            shown.append(AnswerRecord(item.id, a.check.valid_citations if a.shown_draft else [],
                                      abstained=a.text == ABSTAIN, citations_ok=a.check.ok))
            drafts.append(AnswerRecord(item.id, a.check.cited, abstained=model_abstained,
                                       citations_ok=a.check.ok))
            out.write(json.dumps({
                "id": item.id, "category": item.category, "answerable": item.answerable,
                "question": item.question, "gold": item.relevant_chunk_ids,
                "retrieved": a.retrieved, "draft": a.draft, "shown": a.text,
                "cited": a.check.cited, "check": a.check.summary(),
            }, ensure_ascii=False) + "\n")
            print(f"{n}/{len(items)} {item.id}: {a.check.summary()}", file=sys.stderr, flush=True)

    print(f"\n{args.model}, {args.split} split, {len(items)} questions, top {args.k} passages\n")
    for name, records in (("shown (what a reader sees)", shown), ("draft (what the model wrote)", drafts)):
        print(name)
        print(score_answers(items, records).table() + "\n")
    print("citation problems in drafts:", dict(problems) or "none")
    print(f"answers: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
