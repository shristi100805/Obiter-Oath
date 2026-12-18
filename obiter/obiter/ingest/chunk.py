"""Positioned lines to section chunks with stable IDs.

One chunk per section, e.g. ``BNS-s318``. A section longer than MAX_CHUNK_CHARS is split
at its sub-sections, e.g. ``BNS-s2(1)``, ``BNS-s2(2)``. Citations point at these IDs, so
the ID format must not change once the gold set is written.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import pairwise

from pydantic import BaseModel, Field

from obiter.ingest.extract import Line, Region

# Paragraph starts are indented: 142pt for "N." and "(1)", 166pt for "(a)" clauses.
PARA_INDENT_MIN = 136.0
SECTION_INDENT_MAX = 152.0
TITLE_MATCH_TOLERANCE = 8.0  # marginal note starts on the same line as its section

_SECTION_START = re.compile(r"^(\d+)\.\s")
_CHAPTER = re.compile(r"^CHAPTER\s+([IVXLC]+)\b")
# "(2) ...", "[(4) ...", "318. (1) ...", "13. Laws inconsistent ... rights.—(1) ..."
_SUBSECTION_START = re.compile(
    r"^\[?(?:\d+[A-Z]*\.\s+(?:[^\n]{0,300}?\.\s?[—–-]+\s?)?)?\[?\((\d+)\)"
)
_RULE = re.compile(r"^[—–_\-]{3,}$")  # horizontal rule before the Gazette sign-off
_PRINTER_IMPRINT = re.compile(r"^UPLOADED\b|MGIPMRND")
_SENTENCE_END = (".", ";", ":", "—", "–", "?")  # not "-": a trailing hyphen is a broken word
_SMALL_WORDS = {"of", "the", "and", "to", "in", "for", "against", "or", "on", "by", "with"}


class Chunk(BaseModel):
    id: str
    act: str  # statute code, or "SC" for Supreme Court judgments
    unit: str = "section"  # "section", "article" (Constitution) or "judgment"
    section: str | None  # "318", "171B", "21A"; None for judgments
    subsection: str | None = None
    part: int | None = None  # set when a long (sub-)section is split: "ICA-s73-p2"
    title: str | None = None
    chapter: str | None = None
    chapter_title: str | None = None
    text: str
    notes: str | None = None  # official footnotes, e.g. "struck down by the Supreme Court"
    page_start: int | None = None  # None for sources without pages (India Code records)
    page_end: int | None = None  # for judgments: S.C.R. page numbers
    # Judgments only
    doc: str | None = None  # "SC-2015-shreya-singhal"
    citation: str | None = None  # "[2015] 5 S.C.R. 963"
    decided: str | None = None  # ISO date
    opinion_by: str | None = None  # author of the opinion this text belongs to
    paras: list[str] = Field(default_factory=list)  # the court's paragraph numbers, as printed


@dataclass
class _Section:
    number: int | str
    page: int | None
    top: float
    chapter: str | None
    chapter_title: str | None
    paragraphs: list[str] = field(default_factory=list)
    page_end: int | None = None
    title: str | None = None
    notes: str | None = None

    def add_line(self, line: Line) -> None:
        """Gazette layout: paragraph starts are indented past PARA_INDENT_MIN."""
        self.add_text(line.text, indented=line.x0 >= PARA_INDENT_MIN, page=line.page)

    def add_text(self, text: str, indented: bool, page: int | None = None) -> None:
        if page is not None:
            self.page_end = page
        if not self.paragraphs or starts_paragraph(text, self.paragraphs[-1], indented):
            self.paragraphs.append(text)
        else:
            prev = self.paragraphs[-1]
            sep = "" if prev.endswith(("-", "—", "–")) else " "
            self.paragraphs[-1] = prev + sep + text


def starts_paragraph(text: str, prev: str, indented: bool) -> bool:
    """Indented lines usually open a paragraph, but some pages also indent the
    continuation of a clause: '(a) ... anything duly done or' / 'suffered thereunder'.
    A lowercase line after an unfinished sentence is treated as a continuation."""
    if not indented:
        return False
    return not (text[:1].islower() and not prev.rstrip().endswith(_SENTENCE_END))


def is_centered(line: Line, left: float = 118.0, right: float = 478.0) -> bool:
    gap_left, gap_right = line.x0 - left, right - line.x1
    return gap_left > 20 and gap_right > 20 and abs(gap_left - gap_right) < 25


def _is_upper(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters)


def parse_sections(lines: list[Line], expected_sections: int) -> list[_Section]:
    sections: list[_Section] = []
    chapter: str | None = None
    chapter_title: str | None = None
    awaiting_chapter_title = False
    expected = 1

    for line in (ln for ln in lines if ln.region == Region.BODY):
        text = line.text
        if expected > expected_sections and _RULE.match(text):
            break  # last section is done; what follows is the signatory and press line
        m_ch = _CHAPTER.match(text)
        if m_ch and is_centered(line):
            chapter, chapter_title, awaiting_chapter_title = m_ch.group(1), None, True
            continue
        if awaiting_chapter_title and _is_upper(text):
            # Wide chapter titles fill almost the whole column, so don't require centering.
            chapter_title = f"{chapter_title} {text}" if chapter_title else text
            continue
        if is_centered(line) and (_is_upper(text) or text.startswith("Of ")):
            continue  # sub-headings are metadata, not section text
        awaiting_chapter_title = False

        m_sec = _SECTION_START.match(text)
        if (
            m_sec
            and int(m_sec.group(1)) == expected
            and PARA_INDENT_MIN <= line.x0 <= SECTION_INDENT_MAX
            and expected <= expected_sections
        ):
            sections.append(
                _Section(expected, line.page, line.top, chapter, _title_case(chapter_title))
            )
            expected += 1
        if sections:
            sections[-1].add_line(line)

    _attach_titles(sections, [ln for ln in lines if ln.region == Region.TITLE])
    return sections


def _title_case(text: str | None) -> str | None:
    """'OF OFFENCES AFFECTING THE HUMAN BODY' -> 'Of Offences Affecting the Human Body'."""
    if not text:
        return None
    words = text.lower().split()
    return " ".join(
        w if i and w in _SMALL_WORDS else w[:1].upper() + w[1:] for i, w in enumerate(words)
    )


def _attach_titles(sections: list[_Section], title_lines: list[Line]) -> None:
    """Give each marginal-note line to the latest section that starts at or above it.

    A note starts on the same line as its section and runs down the margin, often
    right up to the next section's note, so grouping by vertical gap merges titles.
    """
    by_page: dict[int, list[_Section]] = {}
    for s in sections:
        by_page.setdefault(s.page, []).append(s)
    parts: dict[int, list[str]] = {}
    for ln in title_lines:
        if _PRINTER_IMPRINT.search(ln.text):
            continue
        candidates = [
            s for s in by_page.get(ln.page, []) if s.top <= ln.top + TITLE_MATCH_TOLERANCE
        ]
        if candidates:
            owner = max(candidates, key=lambda s: s.top)
            parts.setdefault(owner.number, []).append(ln.text)
    for sec in sections:
        joined = ""
        for piece in parts.get(sec.number, []):
            sep = "" if joined.endswith("-") else " "
            joined = (joined + sep + piece).strip()
        sec.title = joined.rstrip(".").strip() or None


def to_chunks(
    sections: list[_Section], act: str, max_chars: int, unit: str = "section"
) -> list[Chunk]:
    letter = "a" if unit == "article" else "s"
    chunks: list[Chunk] = []
    for sec in sections:
        base = {
            "act": act,
            "unit": unit,
            "section": str(sec.number),
            "title": sec.title,
            "chapter": sec.chapter,
            "chapter_title": sec.chapter_title,
            "notes": sec.notes,
            "page_start": sec.page,
            "page_end": sec.page_end,
        }
        full = "\n".join(sec.paragraphs)
        groups = _split_subsections(sec.paragraphs) if len(full) > max_chars else []
        if len(groups) < 2:
            groups = [(None, sec.paragraphs)]
        for sub, paras in groups:
            stem = f"{act}-{letter}{sec.number}" + (f"({sub})" if sub else "")
            parts = pack_paragraphs(paras, max_chars)
            for k, part in enumerate(parts, start=1):
                chunks.append(
                    Chunk(
                        id=stem if len(parts) == 1 else f"{stem}-p{k}",
                        subsection=sub,
                        part=None if len(parts) == 1 else k,
                        text="\n".join(part),
                        **base,
                    )
                )
    return chunks


def pack_paragraphs(paragraphs: list[str], max_chars: int) -> list[list[str]]:
    """Pack whole paragraphs into parts of at most max_chars, of roughly equal size (so a
    2,780-character section becomes two ~1,400 parts, not 2,498 + 282). A paragraph
    longer than max_chars becomes a part of its own. Paragraphs are never cut, so a
    quote from one paragraph always sits inside a single chunk."""
    def joined_len(ps: list[str]) -> int:
        return sum(len(p) for p in ps) + max(len(ps) - 1, 0)

    total = joined_len(paragraphs)
    if total <= max_chars or len(paragraphs) == 1:
        return [paragraphs]
    n = -(-total // max_chars)  # ceil: fewest parts that could fit
    cum = [0]
    for p in paragraphs:
        cum.append(cum[-1] + len(p) + (1 if cum[-1] else 0))
    # Cut at the paragraph boundary closest to each multiple of total / n.
    cuts, prev = [], 0
    for k in range(1, n):
        goal = k * total / n
        options = range(prev + 1, len(paragraphs))
        if not options:
            break
        prev = min(options, key=lambda i: abs(cum[i] - goal))
        cuts.append(prev)
    bounds = [0, *sorted(set(cuts)), len(paragraphs)]
    parts = [paragraphs[a:b] for a, b in pairwise(bounds) if b > a]
    # A part can still overflow when paragraph sizes are very uneven: split it again.
    out: list[list[str]] = []
    for part in parts:
        out.extend(pack_paragraphs(part, max_chars) if joined_len(part) > max_chars else [part])
    return out


def _split_subsections(paragraphs: list[str]) -> list[tuple[str, list[str]]]:
    groups: list[tuple[str, list[str]]] = []
    for para in paragraphs:
        m = _SUBSECTION_START.match(para)
        if m and (not groups or int(m.group(1)) == int(groups[-1][0]) + 1):
            groups.append((m.group(1), [para]))
        elif groups:
            groups[-1][1].append(para)
        else:
            groups.append(("1", [para]))
    return groups
