"""PDF to positioned, cleaned lines.

Gazette pages have a body column plus margin notes. Section titles ("marginal notes")
sit in the outer margin: left on even pages, right on odd pages. The other margin
holds cross-references such as "45 of 1860.". Reading the page as plain text mixes
these into the section text, so we read words with coordinates and label each line
by the region it came from.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import pdfplumber

# Layout of the Gazette of India A4 pages (points). Measured on the BNS 2023 PDF.
HEADER_BOTTOM = 76.0  # running header + rule line sit above this
BODY_LEFT = 112.0
BODY_RIGHT = 484.0
LINE_TOLERANCE = 3.0  # words whose tops differ by less than this are on one line


class Region(str, Enum):
    BODY = "body"
    TITLE = "title"  # marginal note naming the section
    XREF = "xref"  # other margin: repealed-act references etc.


@dataclass
class Line:
    page: int  # 1-based
    top: float
    x0: float
    x1: float
    text: str
    region: Region


_SPACE_AFTER_NUMBER = re.compile(r"^(\d+)\.(?=[A-Z(])")
_SPACE_AFTER_MARKER = re.compile(r"(?<![\w(])\(([a-z]{1,4}|\d{1,3})\)(?=[A-Za-z“\"])")


def clean_text(text: str) -> str:
    """Fix spacing lost in extraction: '20.Nothing' -> '20. Nothing', '(b)the' -> '(b) the'."""
    text = _SPACE_AFTER_NUMBER.sub(r"\1. ", text)
    text = _SPACE_AFTER_MARKER.sub(r"(\1) ", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def title_side(page_number: int) -> str:
    return "left" if page_number % 2 == 0 else "right"


def classify(x0: float, x1: float, page_number: int) -> Region:
    # Use the word's start: long margin words can run a few points into the body
    # column (e.g. "private" spans x 90-116), but body text never starts left of 118.
    if x0 < BODY_LEFT:
        side = "left"
    elif x0 >= BODY_RIGHT:
        side = "right"
    else:
        return Region.BODY
    return Region.TITLE if side == title_side(page_number) else Region.XREF


def group_lines(words: list[dict], page_number: int) -> list[Line]:
    """Group words into lines separately for each region, top to bottom."""
    buckets: dict[Region, list[dict]] = {r: [] for r in Region}
    for w in words:
        if w["top"] < HEADER_BOTTOM:
            continue
        buckets[classify(w["x0"], w["x1"], page_number)].append(w)

    lines: list[Line] = []
    for region, ws in buckets.items():
        ws.sort(key=lambda w: (round(w["top"]), w["x0"]))
        current: list[dict] = []
        for w in ws:
            if current and abs(w["top"] - current[0]["top"]) > LINE_TOLERANCE:
                lines.append(_make_line(current, page_number, region))
                current = []
            current.append(w)
        if current:
            lines.append(_make_line(current, page_number, region))
    lines.sort(key=lambda ln: (ln.top, ln.x0))
    return lines


def _make_line(words: list[dict], page_number: int, region: Region) -> Line:
    words = sorted(words, key=lambda w: w["x0"])
    text = clean_text(" ".join(w["text"] for w in words))
    return Line(
        page=page_number,
        top=min(w["top"] for w in words),
        x0=words[0]["x0"],
        x1=words[-1]["x1"],
        text=text,
        region=region,
    )


def extract_lines(pdf_path: Path) -> list[Line]:
    lines: list[Line] = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            words = page.extract_words(keep_blank_chars=False, use_text_flow=False)
            lines.extend(group_lines(words, i))
    return lines
