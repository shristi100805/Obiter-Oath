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
