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
python -m obiter.ingest.fetch      # downloads source PDFs into data/raw/
python -m obiter.ingest.build      # writes data/processed/chunks.jsonl + manifest.json
python -m obiter.index.bm25 "punishment for cheating"
pytest
```

## Progress

- [x] Week 1: BNS 2023 ingested: 358 sections, 474 chunks with stable IDs (`BNS-s318(1)`), titles and chapters from the Gazette's margin notes; BM25 baseline
- [ ] Week 1: other 5 acts, Supreme Court judgments, 100-question gold set
- [ ] Week 2: embeddings, hybrid search, reranker; Oath metrics
