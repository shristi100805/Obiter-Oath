"""India Code / Legislative Department PDF layout to sections (IPC, Constitution).

Layout: one column; each section opens with an indented "12. Title.—Text" paragraph.
Footnotes and their markers are set in a smaller font, so dropping characters below
``min_font_size`` removes both. Chapter or Part headings are centered lines.

The PDF starts with an "Arrangement of Sections" listing every section number in order.
We parse that list first and use it as the expected sequence, so a section is only
recognised when its number is the next one expected. That rejects false starts such as
lists inside a section, and the build fails loudly if a section can't be found.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

from obiter.config import ActSource
from obiter.ingest.chunk import _Section, _title_case

INDENT = 10.0  # a paragraph start is indented at least this far past the left margin
_NUMBERED = re.compile(r"^\[?(\d+[A-Z]{0,3})\.\s+(.*)$")  # strict: used for the TOC
# Body lines only count when the number is the next one expected, so allow the source's
# typos here: "[17 “Government”.—" (no dot) and "[174A .Non-appearance" (dot misplaced).
_BODY_NUMBERED = re.compile(r"^\[?(\d+[A-Z]{0,3})(?:\s?\.\s*|\s+)(\S.*)$")
# "CHAPTER XVI", "PART III", "3[CHAPTER VA" (inserted chapter with its footnote marker)
_HEADING = re.compile(r"^(?:\d{0,2}\[)?(CHAPTER|PART)\s+([IVXLC]+A?)\b")
_PAGE_NUMBER = re.compile(r"^\d{1,4}$")
_RULE_LINE = re.compile(r"^[_—–\-]{5,}$")
_TITLE_END = re.compile(r"\.\s?[—–]|\.-\s?—|\.—")
# Repealed or omitted stubs:
#   "13. [Definition of “Queen”.] Omitted by the A. O. 1950."
#   "[216B. Definition of “harbour” in sections 212, 216 and 216A.] Rep. by ..."
#   "161 to 165A. Rep. by the Prevention of Corruption Act, 1988"
#   "31. [Compulsory acquisition of property.].—Omitted by the Constitution (...)"
_REPEALED_STUB = re.compile(
    r"^(?:\[?\d+[A-Z]{0,3}\.?\s+\[.*?\]"
    r"|\[\d+[A-Z]{0,3}\.\s+[^\]]*\]"
    r"|\d+[A-Z]{0,3}\s+to\s+\d+[A-Z]{0,3}\.)"
    r"\.?\s*[—–-]*\s*(Rep\.|Omitted|Repealed)"
)
# "Right to Equality", "Cultural and Educational Rights": capitalised, no end punctuation
_SUBHEADING = re.compile(r"^[A-Z][A-Za-z ,'’-]{2,70}[A-Za-z]$")
# Centered lines that belong to the section text ("IIIustrations" is a typo in the IPC PDF)
_KEEP_CENTERED = re.compile(r"^\[?(I[Il]{1,2}ustrations?|Explanations?|Exceptions?)\]?\.?$", re.IGNORECASE)


@dataclass
class PdfLine:
    page: int
    top: float
    x0: float
    x1: float
    text: str


def read_lines(
    pdf_path: Path, pages: tuple[int, int], source: ActSource, min_font: float | None = None
) -> list[PdfLine]:
    first, last = pages
    min_font = source.min_font_size if min_font is None else min_font
    out: list[PdfLine] = []
    with pdfplumber.open(pdf_path) as pdf:
        for number in range(first, last + 1):
            full_page = pdf.pages[number - 1]
            page = full_page.filter(
                lambda o: o.get("object_type") != "char" or o.get("size", 0) >= min_font
            )
            for ln in page.extract_text_lines():
                text = re.sub(r"\s+", " ", ln["text"]).strip()
                if (
                    not text
                    or ln["top"] < source.header_bottom
                    or _PAGE_NUMBER.match(text)
                    or _RULE_LINE.match(text)  # rule above the footnotes
                ):
                    continue
                if _maybe_centered(ln, full_page.width) and not any(c.islower() for c in text):
                    # Only small-caps residue has no lowercase at all; re-reading ordinary
                    # lines would pick up text layers that some pages print on top of each
                    # other (Constitution art. 31A).
                    # Headings are set in small caps, whose small capitals are as small as
                    # footnotes, so the font filter turns "OF OFFENCES AFFECTING THE HUMAN
                    # BODY" into "O O H B". Re-read the heading's band without the filter.
                    band = full_page.crop((0, ln["top"] - 1, full_page.width, ln["bottom"] + 1))
                    text = re.sub(r"\s+", " ", band.extract_text() or text).strip()
                out.append(PdfLine(number, ln["top"], ln["x0"], ln["x1"], text))
    return out


def _maybe_centered(ln: dict, page_width: float) -> bool:
    gap_l, gap_r = ln["x0"], page_width - ln["x1"]
    return gap_l > 180 and gap_r > 180 and abs(gap_l - gap_r) < 60


def parse_toc(lines: list[PdfLine], start: str | None, end: str | None) -> list[str]:
    """Section numbers from the Arrangement of Sections, in order."""
    numbers: list[str] = []
    active = start is None
    for ln in lines:
        if start and re.match(start, ln.text):
            active = True
            continue
        if end and active and re.match(end, ln.text):
            break
        m = _NUMBERED.match(ln.text)
        if active and m and m.group(1) not in numbers:
            numbers.append(m.group(1))
    return numbers


def _margins(lines: list[PdfLine]) -> tuple[float, float]:
    xs0 = sorted(round(ln.x0) for ln in lines)
    xs1 = sorted(round(ln.x1) for ln in lines)
    return xs0[len(xs0) // 10], xs1[-len(xs1) // 10]  # robust left and right edges


def _is_centered(ln: PdfLine, left: float, right: float) -> bool:
    gap_l, gap_r = ln.x0 - left, right - ln.x1
    return gap_l > 30 and gap_r > 30 and abs(gap_l - gap_r) < 30


def parse_sections(
    lines: list[PdfLine],
    expected: list[str],
    body_end: str | None,
    chapter_titles: dict[str, str] | None = None,
):
    """Returns (sections, repealed numbers). Raises if an expected section is missing.

    ``chapter_titles`` overrides titles read from the page, for PDFs whose headings are
    unreadable (the IPC's small-caps headings come out as overlapping text layers).
    """
    left, right = _margins(lines)
    sections: list[_Section] = []
    repealed: list[str] = []
    idx = 0  # position in `expected`
    chapter = chapter_title = None
    in_heading = False  # centered lines right after "CHAPTER X" belong to the heading
    pending_title: _Section | None = None  # title still open (wraps to the next line)

    for ln in lines:
        text = ln.text
        if body_end and re.match(body_end, text):
            break
        centered = _is_centered(ln, left, right)
        m_head = _HEADING.match(text)
        if m_head and centered:
            chapter = m_head.group(2)
            chapter_title = (chapter_titles or {}).get(chapter)
            in_heading = True
            continue
        if in_heading and not any(c.islower() for c in text) and not _BODY_NUMBERED.match(text):
            # Heading text after "CHAPTER X". Small-caps headings can extract as garble
            # with odd positions ("O C L A P S"), so don't rely on centering here.
            if text.isupper() and not (chapter_titles or {}).get(chapter):
                chapter_title = f"{chapter_title} {text}" if chapter_title else text
            continue
        if centered and not _KEEP_CENTERED.match(text):
            if _SUBHEADING.match(text) and not text.isupper():
                # Title-case sub-heading, e.g. "Right to Equality", "Of Cheating"
                base = (chapter_title or "").split(": ")[0]
                chapter_title = f"{base}: {text}" if base else text
                in_heading = False
                continue
            if in_heading:
                if text.isupper() and not (chapter_titles or {}).get(chapter):
                    chapter_title = f"{chapter_title} {text}" if chapter_title else text
                continue  # heading line (possibly garbled): never section text
            if text.isupper():
                continue  # other all-caps banner lines
            # anything else that happens to be centered is ordinary text: fall through
        in_heading = False

        indented = ln.x0 >= left + INDENT
        m = _BODY_NUMBERED.match(text)
        if indented and m and idx < len(expected) and m.group(1) == expected[idx]:
            idx += 1
            sec = _Section(m.group(1), ln.page, ln.top, chapter, _clean_chapter_title(chapter_title))
            sections.append(sec)
            pending_title = sec
        if sections:
            sections[-1].add_text(text, indented=indented, page=ln.page)
            if pending_title is sections[-1]:
                pending_title = _set_title(pending_title)

    missing = expected[idx:]
    if missing:
        raise ValueError(f"sections not found in body, starting at {missing[:5]}")
    # Repealed stubs ("13. [Definition of “Queen”.] Omitted by ...") can wrap over lines,
    # so check the whole first paragraph once the section is complete.
    kept = []
    for sec in sections:
        if _REPEALED_STUB.match(sec.paragraphs[0]):
            repealed.append(str(sec.number))
        else:
            kept.append(sec)
    return kept, repealed


def _clean_chapter_title(text: str | None) -> str | None:
    """'FUNDAMENTAL RIGHTS: Right to Equality' -> 'Fundamental Rights: Right to Equality'."""
    if not text:
        return None
    base, _, sub = text.partition(": ")
    base = _title_case(base) if base.isupper() else base
    return f"{base}: {sub}" if sub else base


def _set_title(sec: _Section) -> _Section | None:
    """Title is the text between "12." and ".—"; it may wrap over two lines."""
    after_number = _BODY_NUMBERED.match(sec.paragraphs[0]).group(2)
    m = _TITLE_END.search(after_number)
    if not m:
        return sec if len(after_number) < 400 else None  # keep waiting for the next line
    sec.title = after_number[: m.start()].strip().lstrip("[").strip() or None
    return None


def load_sections(pdf_path: Path, source: ActSource):
    toc_lines = read_lines(pdf_path, source.toc_pages, source, min_font=0)  # no footnotes there
    toc = parse_toc(toc_lines, source.toc_start, source.toc_end)
    if not toc:
        raise ValueError(f"{source.code}: no arrangement of sections found")
    body = read_lines(pdf_path, source.body_pages, source)
    sections, repealed = parse_sections(body, toc, source.body_end, source.chapter_titles)
    return sections, repealed, toc
