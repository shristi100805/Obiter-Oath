"""Run the ingestion flow: raw sources -> chunks.jsonl + manifest.json.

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
    ActSource,
)
from obiter.ingest import indiacode, inline_pdf
from obiter.ingest.chunk import Chunk, _Section, parse_sections, to_chunks
from obiter.ingest.extract import extract_lines
from obiter.ingest.fetch import sha256_of


def load_act(src: ActSource) -> tuple[list[_Section], list[str], dict]:
    """Sections for one act, the numbers skipped as repealed, and checks for the manifest.

    Every loader validates its sections against an independent list and raises when
    one is missing, so a parsing mistake stops the build instead of silently losing law.
    """
    path = RAW_DIR / src.filename
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: run python -m obiter.ingest.fetch {src.code}")
    if src.kind == "gazette_pdf":
        sections = parse_sections(extract_lines(path), src.expected_sections)
        found = [s.number for s in sections]
        if found != list(range(1, src.expected_sections + 1)):
            missing = sorted(set(range(1, src.expected_sections + 1)) - set(found))
            raise ValueError(f"{src.code}: expected sections 1..{src.expected_sections}, missing {missing}")
        return sections, [], {"checked_against": f"sections 1..{src.expected_sections}"}
    if src.kind == "inline_pdf":
        sections, repealed, toc = inline_pdf.load_sections(path, src)
        return sections, repealed, {"checked_against": f"arrangement of sections ({len(toc)} entries)"}
    if src.kind == "indiacode_api":
        sections, repealed = indiacode.load_sections(path)
        gaps = indiacode.check_numbering([str(s.number) for s in sections], repealed)
        if gaps:
            raise ValueError(f"{src.code}: section numbers missing from India Code records: {gaps}")
        return sections, repealed, {"checked_against": "continuous numbering of India Code records"}
    raise ValueError(f"unknown source kind {src.kind}")


def build() -> list[Chunk]:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    all_chunks: list[Chunk] = []
    acts_meta = {}
    for code, src in ACTS.items():
        sections, repealed, checks = load_act(src)
        chunks = to_chunks(sections, code, MAX_CHUNK_CHARS, unit=src.unit)
        untitled = [str(s.number) for s in sections if not s.title]
        if untitled:
            raise ValueError(f"{code}: sections without a title: {untitled[:10]}")
        all_chunks.extend(chunks)
        acts_meta[code] = {
            "title": src.title,
            "source_kind": src.kind,
            "url": src.url,
            "raw_file": src.filename,
            "sha256": sha256_of(RAW_DIR / src.filename),
            "unit": src.unit,
            "sections": len(sections),
            "repealed_or_omitted": repealed,
            "chunks": len(chunks),
            **checks,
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
