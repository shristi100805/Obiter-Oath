"""Compare retrievers on the gold set.

    python -m obiter.eval.run                       # dev split: bm25, dense, hybrid
    python -m obiter.eval.run --rerank              # also bm25+dense+cross-encoder
    python -m obiter.eval.run --split test          # the test split: use sparingly
"""

from __future__ import annotations

import argparse

from oath.metrics import evaluate_retrieval, paired_difference
from oath.schema import load_gold

from obiter.eval.gold import GOLD_PATH, _source
from obiter.index.bm25 import BM25Index
from obiter.index.hybrid import HybridIndex
from obiter.ingest.build import load_chunks

KS = (1, 5, 10)
# group_hit: the right act or judgment anywhere in the top k, even if not the gold passage.
SHOW = ["hit@1", "hit@10", "mrr", "ndcg@10", "group_hit@1", "group_hit@10"]


def as_retriever(index):
    return lambda q, k: [h.chunk_id for h in index.search(q, k=k)]


def build_systems(chunks, rerank: bool, dense_model: str, reranker_model: str):
    from obiter.index.dense import DenseIndex

    bm25 = BM25Index(chunks)
    dense = DenseIndex.from_model(chunks, dense_model)
    hybrid = HybridIndex([bm25, dense])
    systems = {"bm25": bm25, "dense": dense, "hybrid": hybrid}
    if rerank:
        from obiter.index.rerank import Reranker, cross_encoder_scorer

        scorer = cross_encoder_scorer(reranker_model)
        from obiter.index.holding import HoldingReorder

        systems["dense+rerank"] = Reranker(dense, chunks, scorer)
        systems["hybrid+rerank"] = Reranker(hybrid, chunks, scorer)
        systems["dense+rerank+holding"] = HoldingReorder(systems["dense+rerank"], chunks)
    return systems


def main(argv: list[str] | None = None) -> int:
    from obiter.index.dense import DEFAULT_MODEL
    from obiter.index.rerank import DEFAULT_RERANKER

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    p.add_argument("--rerank", action="store_true")
    p.add_argument("--dense-model", default=DEFAULT_MODEL,
                   help="e.g. BAAI/bge-base-en-v1.5; query prefixes for known models are automatic")
    p.add_argument("--reranker-model", default=DEFAULT_RERANKER)
    p.add_argument("--categories", action="store_true", help="also print per-category tables")
    args = p.parse_args(argv)

    items = [i for i in load_gold(GOLD_PATH) if args.split == "all" or i.split == args.split]
    answerable = [i for i in items if i.answerable]
    systems = build_systems(load_chunks(), args.rerank, args.dense_model, args.reranker_model)
    print(f"{args.split}: {len(answerable)} answerable questions "
          f"({len(items) - len(answerable)} unanswerable skipped)\n")

    per_q: dict[str, list[float]] = {}
    for name, index in systems.items():
        report = evaluate_retrieval(as_retriever(index), items, KS, group=_source)
        print(f"== {name}")
        print(report.table(SHOW) if args.categories else
              "  ".join(f"{m} {report.overall[m]}" for m in SHOW))
        print()
        per_q[name] = report.scores("mrr")

    base = "bm25"
    for name in systems:
        if name != base:
            d, lo, hi = paired_difference(per_q[base], per_q[name])
            print(f"MRR {name} - {base}: {d:+.3f}  95% CI [{lo:+.3f}, {hi:+.3f}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
