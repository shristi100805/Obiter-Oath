"""Central settings: paths, data version and the list of sources."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
CHUNKS_PATH = PROCESSED_DIR / "chunks.jsonl"
MANIFEST_PATH = PROCESSED_DIR / "manifest.json"

DATA_VERSION = "v1-bns"

# Sections longer than this are split at sub-section boundaries.
MAX_CHUNK_CHARS = 2500


@dataclass(frozen=True)
class ActSource:
    code: str  # prefix used in chunk IDs, e.g. "BNS" -> "BNS-s318"
    title: str
    url: str
    filename: str
    expected_sections: int


ACTS: dict[str, ActSource] = {
    "BNS": ActSource(
        code="BNS",
        title="The Bharatiya Nyaya Sanhita, 2023 (No. 45 of 2023)",
        url="https://egazette.gov.in/WriteReadData/2023/250883.pdf",
        filename="bns_2023.pdf",
        expected_sections=358,
    ),
}
