"""Run the ingestion flow: raw PDF -> chunks.jsonl + manifest.json.

Usage: python -m obiter.ingest.build
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date

from obiter.config import (
    ACTS,
    CHUNKS_PATH,
    DATA_VERSION,
    MANIFEST_PATH,
    MAX_CHUNK_CHARS,
    PROCESSED_DIR,
    RAW_DIR,
)
from obiter.ingest.chunk import Chunk, parse_sections, to_chunks
from obiter.ingest.extract import extract_lines
from obiter.ingest.fetch import sha256_of


def build() -> list[Chunk]:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    all_chunks: list[Chunk] = []
    acts_meta = {}
    for code, src in ACTS.items():
        pdf = RAW_DIR / src.filename
        if not pdf.exists():
            raise FileNotFoundError(f"{pdf} missing: run python -m obiter.ingest.fetch {code}")
        sections = parse_sections(extract_lines(pdf), src.expected_sections)
        found = [s.number for s in sections]
        if found != list(range(1, src.expected_sections + 1)):
            missing = sorted(set(range(1, src.expected_sections + 1)) - set(found))
            raise ValueError(f"{code}: expected sections 1..{src.expected_sections}, missing {missing}")
        chunks = to_chunks(sections, code, MAX_CHUNK_CHARS)
        all_chunks.extend(chunks)
        acts_meta[code] = {
            "title": src.title,
            "url": src.url,
            "sha256": sha256_of(pdf),
            "sections": len(sections),
            "chunks": len(chunks),
            "sections_without_title": [s.number for s in sections if not s.title],
        }

    ids = Counter(c.id for c in all_chunks)
    dupes = [i for i, n in ids.items() if n > 1]
    if dupes:
        raise ValueError(f"duplicate chunk IDs: {dupes[:10]}")

    with CHUNKS_PATH.open("w", encoding="utf-8") as f:
        for c in all_chunks:
            f.write(c.model_dump_json() + "\n")
    manifest = {
        "data_version": DATA_VERSION,
        "built_on": date.today().isoformat(),
        "chunk_count": len(all_chunks),
        "max_chunk_chars": MAX_CHUNK_CHARS,
        "acts": acts_meta,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return all_chunks


def load_chunks(path=CHUNKS_PATH) -> list[Chunk]:
    with open(path, encoding="utf-8") as f:
        return [Chunk.model_validate_json(line) for line in f if line.strip()]


if __name__ == "__main__":
    chunks = build()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    print(json.dumps(manifest, indent=2))
