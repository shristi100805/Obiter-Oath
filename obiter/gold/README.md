# Gold set

`gold.jsonl` holds the 100 questions that every Obiter number is measured against. It
is the most valuable file in the project: if the questions are easy or the answers are
wrong, every metric is meaningless.

**Status: draft.** All 100 items were drafted by Claude from the corpus text, and every
cited chunk and answer was checked against that text. They have not yet been reviewed by
a person: each item's `notes` says so. Until a human has checked them (see Review below),
treat scores against this file as provisional. When you check an item, replace its note.

`examples.jsonl` has six worked examples, one per category, checked against the corpus.
They show the format; they are not part of the gold set. Copy any you keep into
`gold.jsonl` with a `q` id, after re-checking them yourself.

## Format

One JSON object per line:

```json
{"id": "q001", "category": "statute_lookup", "split": "test",
 "question": "A man lied to me so that I would hand my savings over to him. Which part of the new criminal law covers this?",
 "relevant_chunk_ids": ["BNS-s318(1)-p1", "BNS-s318(4)"],
 "reference_answer": "This is cheating under Section 318 of the Bharatiya Nyaya Sanhita, 2023 ...",
 "notes": "optional, for you and reviewers"}
```

- `relevant_chunk_ids`: the exact chunks a correct answer must rest on. Statute sections
  that are split have IDs like `BNS-s318(1)-p1`; judgments have page IDs like
  `SC-2017-puttaswamy-pg1000-2`. Empty only for `unanswerable`.
- `reference_answer`: 2–4 sentences, saying what the law says and where.
- `split`: 20 `dev` (for tuning prompts and settings), 80 `test` (only for final numbers).

## Categories

| Category | Question | Must cite |
|---|---|---|
| `statute_lookup` | Which provision applies, what it says or punishes | the section |
| `definition` | How an act defines a term | the definition clause |
| `case_holding` | What the Supreme Court held | at least one `SC-` chunk |
| `multi_hop` | Needs two sources, e.g. a section and a judgment | chunks from 2+ sources |
| `old_to_new` | An IPC section and its BNS replacement | the IPC and the BNS chunk |
| `unanswerable` | Outside the corpus (10–15% of the set) | nothing |

Suggested mix for 100: about 25 statute lookup, 15 definition, 20 case holding,
15 multi-hop, 12 old-to-new, 13 unanswerable. Spread them over all six acts and the
judgments.

## How to write a question

1. Read the source first. Find the chunk:
   ```
   python -m obiter.index.bm25 "words from the topic"
   python -m obiter.eval.gold show BNS-s318
   ```
2. Write the question the way a non-lawyer would ask it. Don't copy the section's
   wording or title: "Someone tricked me into paying" rather than "What is the punishment
   for cheating?". Otherwise keyword search scores well without understanding anything.
3. List every chunk the answer needs. If a section is split into parts, name the part(s)
   that hold the answer.
4. Write the reference answer from the text, not from memory, and check every section
   number against the chunk.
5. For a judgment, cite the page where the holding is printed. Prefer the court's
   conclusion or order over the facts. `show` prints which judge wrote each chunk, so
   don't cite a dissent as the holding.
6. For unanswerable questions, pick topics that are plausibly legal but not in the
   corpus (limitation, tax, property transfer, family law), and say what is missing.

Then run the checker:

```
python -m obiter.eval.gold check
```

It fails on unknown chunk IDs (and suggests the right ones), wrong categories and
missing citations. It warns when a question repeats a section's title, and it reports
progress towards 100 questions and how many questions plain BM25 already answers at
rank 1. If most do, paraphrase more.

## Review

Ask a second person, ideally a law student, to review 20 questions (both the answer and
the cited chunks). Record their agreement in the main README. Then freeze the corpus and
this file: from that point, changing a chunk ID means updating the gold set.

The review page in [review/](review/) shows each question with its reference answer, the
passages it cites and the top passages the current retriever finds, and saves the
reviewer's decisions: cited passages that are not needed, retrieved passages that are
also correct (for example, a concurring judge stating the same holding), questions that
need rewriting, and notes.

```
python -m obiter.eval.review export gold/review/review.json   # data for the page (needs the models)
python -m obiter.eval.review apply decisions.json --dry-run   # preview, then run without --dry-run
```

`apply` takes the page's decisions (its Copy button, or read from its saved store) and
updates `relevant_chunk_ids` and `notes` here. Questions marked "Needs rewrite" are only
flagged in `notes`: rewrite them by hand, then run `python -m obiter.eval.gold check`.
