"""India Code section records (saved by fetch.py as JSON) to sections.

Each record holds one section's official text as HTML. Paragraphs are separated by
``<br/><hr .../>``, footnote markers are ``<sup>n</sup>``, and footnotes come separately.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

from obiter.ingest.chunk import _Section

_PARA_SPLIT = re.compile(r"<hr\b[^>]*>", re.IGNORECASE)
_SUP = re.compile(r"<sup>.*?</sup>", re.IGNORECASE | re.DOTALL)
_SECTION_NUMBER = re.compile(r"^\d+[A-Z]*$")
# "[66A. Punishment for sending offensive messages ..., etc.—Any person ..."
_INLINE_HEADING = re.compile(r"^\[?(\d+[A-Z]*)\.\s+(.{3,300}?)\.?\s?—")
_REPEALED_TITLE = re.compile(r"^\[?(repealed|omitted)\b", re.IGNORECASE)


def html_to_text(fragment: str) -> str:
    text = BeautifulSoup(_SUP.sub("", fragment), "html.parser").get_text(" ")
    text = text.replace("�", "—")  # a broken em dash in some records: "context:�"
    text = re.sub(r"\s*-{2,3}\s*", "—", text)  # "requires,---" -> "requires,—"
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+([,;:.)\]])", r"\1", text)  # "India ]" -> "India]"


def html_to_paragraphs(html: str) -> list[str]:
    return [p for p in (html_to_text(part) for part in _PARA_SPLIT.split(html or "")) if p]


def load_sections(path: Path) -> tuple[list[_Section], list[str]]:
    """Returns (sections in order, numbers of repealed/omitted sections that were skipped)."""
    records = json.loads(path.read_text(encoding="utf-8"))
    records = [r for r in records if r.get("section_number") and _SECTION_NUMBER.match(r["section_number"].strip())]
    records.sort(key=lambda r: (int(r.get("order") or 0), _sort_key(r["section_number"])))

    sections: list[_Section] = []
    skipped: list[str] = []
    seen: set[str] = set()
    for r in records:
        number = r["section_number"].strip()
        if number in seen:
            raise ValueError(f"duplicate section {number} in {path.name}")
        seen.add(number)

        paragraphs = html_to_paragraphs(r["html"])
        title = (r.get("title") or "").strip().rstrip(".").strip() or None
        heading = _INLINE_HEADING.match(paragraphs[0]) if paragraphs else None
        if heading and heading.group(1) == number:
            # Inserted or omitted sections carry their real heading in bold inside the
            # text, while the record title just says "Omitted."
            title = heading.group(2).strip()
        elif title and _REPEALED_TITLE.match(title):
            skipped.append(number)
            continue
        if not paragraphs or not any(len(p) > 25 for p in paragraphs):
            skipped.append(number)  # stub such as "[Repealed.]"
            continue

        # Footnotes read "<sup>1</sup>. Subs. by ..."; drop the dot left by the marker.
        notes = " ".join(
            re.sub(r"^\.\s*", "", p) for p in html_to_paragraphs(r.get("footnote_html") or "")
        ) or None
        sections.append(
            _Section(
                number=number,
                page=None,
                top=0.0,
                chapter=None,
                chapter_title=None,
                paragraphs=paragraphs,
                title=title,
                notes=notes,
            )
        )
    return sections, skipped


def _sort_key(number: str) -> tuple[int, str]:
    m = re.match(r"(\d+)([A-Z]*)", number)
    return (int(m.group(1)), m.group(2)) if m else (0, number)


def check_numbering(numbers: list[str], skipped: list[str]) -> list[int]:
    """Every whole number from 1 to the highest section should be present or skipped."""
    present = {int(re.match(r"\d+", n).group()) for n in [*numbers, *skipped]}
    return [n for n in range(1, max(present) + 1) if n not in present]
