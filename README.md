# Obiter + Oath

A legal research assistant that never cites a source it can't point to, plus the
evaluation toolkit that proves it.

| Folder | What it is |
|--------|-----------|
| [`obiter/`](obiter/) | Legal research assistant for Indian law. Every citation points to a statute section and is checked against the source text. |
| [`oath/`](oath/) | Reusable evaluation toolkit for RAG systems. Obiter is its first user. |

Obiter is a research aid, not legal advice.

## Setup

```
python -m venv .venv
.venv\Scripts\activate          # Windows; use source .venv/bin/activate elsewhere
pip install -e "obiter[dev]" -e "oath[dev]"
```

## Build the corpus

```
cd obiter
python -m obiter.ingest.fetch      # downloads acts and judgments into data/raw/ (~200 MB)
python -m obiter.ingest.build      # writes data/processed/chunks.jsonl + manifest.json
python -m obiter.index.bm25 "punishment for cheating"
pytest
```

## Corpus v1

| Code | Act | Units | Chunks | Read from |
|------|-----|-------|--------|-----------|
| BNS | Bharatiya Nyaya Sanhita, 2023 | 358 sections | 492 | Gazette PDF (titles from margin notes) |
| IPC | Indian Penal Code, 1860 (as amended; repealed 2024) | 547 sections | 554 | India Code-format PDF |
| COI | Constitution of India, Part III | 27 articles | 49 | Legislative Department PDF |
| ICA | Indian Contract Act, 1872 | 192 sections | 199 | India Code section records |
| ITA | Information Technology Act, 2000 (as amended) | 110 sections | 118 | India Code section records |
| CPA | Consumer Protection Act, 2019 | 107 sections | 187 | India Code section records |

Plus **32 landmark Supreme Court judgments** on these acts (Puttaswamy, Maneka Gandhi,
Shreya Singhal, Navtej Johar, Bachan Singh, Satyabrata Ghose and others), from the official
Supreme Court Reports via the CC-BY-4.0
[Indian Supreme Court Judgments](https://registry.opendata.aws/indian-supreme-court-judgments/)
dataset. Only the court's text is kept (no editors' headnotes), each chunk records the
opinion's author, and IDs are anchored to S.C.R. pages: `SC-2015-shreya-singhal-pg1023-1`.
Older volumes are OCR'd scans, so judgment text has OCR errors.

Chunk IDs are stable and are what citations point to: `IPC-s498A`, `COI-a21A`, `BNS-s2(28)`
(a sub-section of a long section), `ICA-s73-p2` (part 2 of a long section with no
sub-sections). Chunks are at most 2,500 characters; long sections are split only at
paragraph boundaries, so a quoted paragraph always sits inside one chunk.
Each act is checked against an independent list of its sections (the Arrangement of
Sections, or continuous numbering) and the build fails if one is missing. Repealed sections
are left out and listed in the manifest. Sources and hashes: [SOURCES.md](obiter/data/SOURCES.md).

## Progress

- [x] Week 1: six acts ingested, 1,599 chunks with stable IDs, titles and chapters; BM25 baseline
- [x] Week 1: 32 Supreme Court judgments, 5,640 page-anchored chunks with opinion authors (7,239 chunks in all)
- [x] Week 1: gold-set format, checker and six worked examples ([obiter/gold](obiter/gold/))
- [x] Week 1: 100 gold questions drafted and checked against the corpus (20 dev / 80 test; BM25 gets 10/87 at rank 1)
- [ ] Week 1: human review of the gold set, then freeze the corpus
- [x] Week 2: Oath metrics (hit/recall/MRR/nDCG, bootstrap CIs), dense index, RRF hybrid, cross-encoder reranker; `python -m obiter.eval.run --rerank`
- [x] Week 2: judgment-level metric (`group_hit@k`: right act or judgment, any passage) and a bge-base comparison
- [ ] Week 2: pick the right passage inside a judgment. On dev (17 answerable), MiniLM + rerank finds the
  right act or judgment at rank 1 for 16/17 but the gold passage for only 4/17; on case holdings it
  returns argument and background pages, not the page with the holding. bge-base-en-v1.5 did not help
  (dense MRR 0.25 vs MiniLM 0.30, within noise), so MiniLM stays the default.
- [x] Week 2: bge-reranker-base replaces the MS MARCO reranker (best on dev; 17 questions is too few to
  call it significant). Case holdings: gold page now in the top 10 for 2/4, but still never at rank 1.
- [x] Week 2: holding-page reordering ([obiter/index/holding.py](obiter/obiter/index/holding.py)). A judgment's
  holding sits in the Order of the Court or the last pages of an opinion, so judgment pages are re-sorted
  by reranker score + 0.5 × position in their opinion; statute sections keep their ranks. Weight chosen on
  dev, then checked once on **test** (70 answerable): MRR 0.395 → 0.446 (+0.051, 95% CI [+0.011, +0.098]);
  case holdings at rank 1 went from 1/16 to 4/16, multi-hop 2/13 to 4/13; other categories unchanged.
- [x] Week 2: tried reranking more candidates (dense top 50 and 100 hold 85% and 91% of gold passages vs 79%
  in the top 30). It made ranking worse on dev (MRR 0.375 → 0.32 at 50, 0.28 at 100; with the holding
  reorder 0.43 → 0.37 / 0.34), and fusing dense and reranker ranks with RRF did not recover it. The
  reranker stays at 30 candidates.
- [ ] Remaining misses: the gold page is often not in the reranker's top 30 at all, and in multi-judge
  benches each concurring opinion ends with its own conclusion, some of which state the same holding
  (worth checking in the gold-set review).
- [x] Week 3: citation checker ([obiter/answer/cite.py](obiter/obiter/answer/cite.py)). Answers cite chunk IDs
  in brackets (`... seven years [BNS-s318(4)].`). A citation fails if the ID is invented, or real but not
  among the passages the writer was given; a quotation fails if its words are not in a cited passage
  (matched on letters only, since OCR'd judgments lose spaces); a sentence with no citation is flagged.
  The answer pipeline ([obiter/answer/pipeline.py](obiter/obiter/answer/pipeline.py)) shows only drafts
  that pass and abstains otherwise. Oath scores answers by abstention, citation validity and whether
  the cited passages are gold ([oath/answers.py](oath/oath/answers.py)).
- [x] Week 3: Gemini writes the answers ([obiter/answer/writers.py](obiter/obiter/answer/writers.py); key in `.env`,
  see `.env.example`; `pip install -e "obiter[gemini]"`). `python -m obiter.eval.answers` answers the gold
  questions and scores them. Gemini 3.5 Flash-Lite on dev (20 questions): all 12 answers it wrote passed the
  citation check, 10 of 12 cite a gold passage, all 3 unanswerable questions refused, 12 of 17 answerable
  ones answered. Four of the five it declined had no gold passage among the 8 it was given.
- [x] Week 3: model judge for correctness ([oath/judge.py](oath/oath/judge.py), `python -m obiter.eval.judge`):
  correct / partial / incorrect against the gold reference answer, with agreement (accuracy, Cohen's
  kappa) against human labels. `--probes` first grades 8 hand-made flawed answers
  ([gold/judge_probes.jsonl](obiter/gold/judge_probes.jsonl)); the Flash-Lite judge gets 8/8 after the
  prompt was told a wrong number is incorrect, not partial. It grades all 12 Flash-Lite dev answers
  correct. The judge is the same model as the writer, so this is not yet trusted.
- [ ] Week 3: human verdicts for the 12 dev answers ([gold/labels/](obiter/gold/labels/)), to calibrate the
  judge; compare Gemini 3.8 Flash as writer.

| Dev, 17 answerable | MRR | hit@1 | hit@10 | right source @1 |
|---|---|---|---|---|
| BM25 | 0.09 | 0.06 | 0.18 | 0.35 |
| Dense, MiniLM-L6 | 0.30 | 0.24 | 0.59 | 0.76 |
| Dense, bge-base | 0.25 | 0.18 | 0.47 | 0.53 |
| Hybrid (RRF), MiniLM | 0.22 | 0.18 | 0.35 | 0.59 |
| Hybrid + rerank (MS MARCO MiniLM) | 0.30 | 0.24 | 0.47 | 0.94 |
| Dense + rerank (MS MARCO MiniLM) | 0.29 | 0.18 | 0.59 | 0.88 |
| Hybrid + rerank (bge-reranker-base) | 0.34 | 0.29 | 0.59 | 0.76 |
| **Dense + rerank (bge-reranker-base)** | **0.38** | **0.29** | **0.65** | 0.76 |
