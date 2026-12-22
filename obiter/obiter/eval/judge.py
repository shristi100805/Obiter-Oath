"""Grade written answers against the gold reference answers with a model judge.

    python -m obiter.eval.judge data/processed/answers/gemini-3.5-flash-lite-dev.jsonl
    python -m obiter.eval.judge ANSWERS --human gold/labels/dev-flash-lite.jsonl

Only answers a reader would see are graded (answerable questions where the system did not
abstain); abstentions are already scored by ``obiter.eval.answers``.

--probes      first grades hand-made flawed answers (gold/judge_probes.jsonl: wrong sentence,
              reversed holding, half an answer) and reports how many get the expected verdict.
              A judge that passes everything real but misses these is too lenient to trust.

--human PATH  compares the judge with human verdicts in PATH. If PATH does not exist, a
              template is written there instead: one line per graded answer with an empty
              "verdict" to fill in with correct, partial or incorrect. The template does not
              show the judge's verdicts, so the labels stay blind.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from oath.judge import VERDICTS, agreement, correctness, judge
from oath.schema import load_gold

from obiter.answer.cite import ABSTAIN
from obiter.eval.answers import cached
from obiter.eval.gold import GOLD_PATH

PROBES_PATH = GOLD_PATH.parent / "judge_probes.jsonl"


def graded_rows(answers_path: Path) -> list[dict]:
    with open(answers_path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return [r for r in rows if r["answerable"] and r["shown"] != ABSTAIN]


def write_template(path: Path, rows: list[dict], refs: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"id": r["id"], "question": r["question"], "reference": refs[r["id"]],
                                "answer": r["shown"], "verdict": "", "note": ""},
                               ensure_ascii=False) + "\n")


def read_labels(path: Path) -> dict[str, str]:
    labels = {}
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            v = row.get("verdict", "").strip().lower()
            if v and v not in VERDICTS:
                raise ValueError(f"{path}:{n}: verdict {v!r} is not one of {VERDICTS}")
            if v:
                labels[row["id"]] = v
    return labels


def main(argv: list[str] | None = None) -> int:
    from obiter.answer.writers import GEMINI_MODEL, gemini_writer

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("answers", type=Path, help="a JSONL file written by obiter.eval.answers")
    p.add_argument("--model", default=GEMINI_MODEL, help="the judge model")
    p.add_argument("--pause", type=float, default=4.0)
    p.add_argument("--patient", type=float, metavar="MINUTES")
    p.add_argument("--probes", action="store_true", help="also grade known-flawed answers")
    p.add_argument("--human", type=Path, help="human verdicts to compare with (template if missing)")
    args = p.parse_args(argv)

    refs = {i.id: i.reference_answer for i in load_gold(GOLD_PATH)}
    rows = graded_rows(args.answers)
    if args.human and not args.human.exists():
        write_template(args.human, rows, refs)
        print(f"Wrote a template with {len(rows)} answers to {args.human}: fill in each verdict "
              f"({', '.join(VERDICTS)}), then run this command again.")
        return 0

    model = cached(gemini_writer(args.model, pause=args.pause,
                                 patience_s=args.patient * 60 if args.patient else None),
                   f"judge:{args.model}")
    if args.probes:
        questions = {i.id: i.question for i in load_gold(GOLD_PATH)}
        with open(PROBES_PATH, encoding="utf-8") as f:
            probes = [json.loads(line) for line in f if line.strip()]
        passed = 0
        for pr in probes:
            j = judge(model, questions[pr["id"]], refs[pr["id"]], pr["answer"])
            passed += j.verdict == pr["expected"]
            mark = "ok  " if j.verdict == pr["expected"] else "MISS"
            print(f"probe {mark} {pr['id']} {pr['flaw']}: expected {pr['expected']}, got {j.verdict}")
        print(f"probes: {passed}/{len(probes)} as expected\n")

    out_path = args.answers.with_name(f"{args.answers.stem}.judged-{args.model}.jsonl")
    verdicts: dict[str, str] = {}
    with open(out_path, "w", encoding="utf-8") as out:
        for n, r in enumerate(rows, start=1):
            j = judge(model, r["question"], refs[r["id"]], r["shown"])
            verdicts[r["id"]] = j.verdict
            out.write(json.dumps({"id": r["id"], "verdict": j.verdict, "reason": j.reason},
                                 ensure_ascii=False) + "\n")
            print(f"{n}/{len(rows)} {r['id']}: {j.verdict}: {j.reason}", file=sys.stderr, flush=True)

    c = correctness(list(verdicts.values()))
    unparsed = sum(v == "unparsed" for v in verdicts.values())
    print(f"\njudge {args.model} on {args.answers.name}: {len(rows)} answers graded"
          + (f", {unparsed} unparsed" if unparsed else ""))
    if c:
        print("  ".join(f"{k} {v:.2f}" for k, v in c.items()))
    if args.human:
        print("\nagreement with human labels:\n" + agreement(read_labels(args.human), verdicts).table())
    print(f"verdicts: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
