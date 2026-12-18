"""Supreme Court judgments, as printed in the Supreme Court Reports (S.C.R.).

The PDFs come from the Indian Supreme Court Judgments open dataset (CC-BY-4.0), which
holds the official S.C.R. volumes. Each PDF is one reported judgment: the editors'
headnote first, then the court's text. Only the court's text is kept; the headnote is the
reporter's summary, not the judgment, and must never be cited as if the court said it.

Chunk IDs are anchored to S.C.R. pages, the standard Indian pin cite: the paragraphs that
start on page 1023 of Shreya Singhal become ``SC-2015-shreya-singhal-pg1023-1``,
``-pg1023-2``. A parsing fix on one page leaves every other page's IDs alone. The court's
own paragraph numbers ride along as metadata where printed: they cannot be IDs, because
older judgments have none, multi-judge judgments restart them for each opinion, and OCR
garbles some.

Older volumes are scanned and OCR'd, so the text has OCR errors ("Section 66Aofthe").
A citation checker must match judgment quotes tolerantly.
"""

from __future__ import annotations

import hashlib
import inspect
import pickle
import re
from collections import Counter
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from statistics import median

import pdfplumber

from obiter.ingest.chunk import Chunk, pack_paragraphs

# "The Judgment of the Court was delivered by", "The following Judgments were delivered:",
# "The Order of the Court was delivered by". The court's text starts on the next line.
# OCR noise is allowed: "The folio wing Judgments were delivered", "The Judgement of the
# . Court was delivered by . . .".
_START = re.compile(
    r"\bThe\s+(?:\S+\s+){0,2}?(?:Judg\w*|Orders?)\b.{0,60}?\b(?:was|were)\s+delivered"
    r"(?:\s+by)?[\s:.\-—–]*"
)
# Recent reports (2020 on) drop that line and print a "JUDGMENT" heading instead.
_JUDGMENT_HEADING = re.compile(r"^\W*J\s?U\s?D\s?G\s?M\s?E\s?N\s?T\W*$")
# An opinion whose author's name, set in small capitals, was lost by OCR: "J.-This writ ..."
# Only the dash form, or "C.J." before text: "J. Maclean" (an initial) and "J. Right to
# refuse treatment" (a lettered heading) are not opinions.
_UNNAMED_OPINION = re.compile(r"^(?:J\.\s?[-—–]\s*[A-Z]|C\.\s?J\.\s+[A-Z])")
# Running header: "982 SUPREME COURT REPORTS [2015] 5 S.C.R." / "SHREYA SINGHAL v. UNION ... 981"
_HEADER = re.compile(r"S\.?\s?C\.?\s?R\b|REPORTS|\bv\.|^\W*\d{1,4}\W*$")
# Margin line letters A-H, plus what OCR makes of them ("c", "8", "0", "�").
_MARGIN_TOKEN = re.compile(r"^[A-Hc80\W]{1,2}$")
# An opinion starts with its author in capitals: "R. F. NARIMAN, J.", "PER DR. D.Y.
# CHANDRACHUD, J.:", "J.S. KHEHAR, CJI", "MUKHERJEA J.-The facts ...".
# "DELIVERED BY B.P. JEEVAN REDDY, J." introduces an opinion written for several judges.
_OPINION = re.compile(
    r"^(?:PER\s+|DEL\w{3,6}\s+BY\s+)?"
    r"(?P<name>(?:DR[.:]?\s*)?[A-Z][A-Za-z.\s'~]{0,45}?[A-Za-z]{2,})\s*[,.]?\s*"
    r"(?P<title>C\.?\s?J\.?\s?I\.?|CJI|C\.?\s?J[.,]|J[.,]|JJ\.)"
    r"(?=\s*(?:\((?:dissenting|concurring)\)|[:.\-—–\[(]|[\dlI]+\.|$|[A-Z\"'“‘]))"
)
# A line that is only a judge's name: "S. A. BOBDE, J.", "SANJAY KISHAN KAUL, .J ..",
# "J.S. KHEHAR, CJI (dissenting)". OCR may garble the punctuation.
_OPINION_ONLY = re.compile(
    r"^\W{0,2}(?:PER\s+|DEL\w{3,6}\s+BY\s+)?(?P<name>(?:DR[.:]?\s*)?[A-Z][A-Za-z.\s'~]{2,45}?)"
    r"\s*[,.]?\s*\.?\s*"
    r"(?P<title>CJI|C\.\s?J\.?\s?I?|J)\s*[.:;,\s]*(?:\((?:dissenting|concurring)\))?\W*$"
)
# Odd pages repeat the author of the current opinion under the header: "[R. F. NARIMAN, J.]"
_RUNNING_AUTHOR = re.compile(r"\b(?:J|CJI|C\.\s?J)\s*[.,;:]?\s*[\])]")
# Header fragments that OCR can merge into the first body line of a page.
_HEADER_FRAGMENT = re.compile(
    r"[\[I(]\s*(?:DR[.:]?\s*)?[A-Z][A-Z.\s;:,]{2,40}?\.?\s*J\s*[.,;:]?\s*[\])]"
    r"|\[\d{4}[\])]\s*\S{1,8}\s*S\.\s?C\.\s?R\.?|SUPREME COURT REPORTS"
)
# OCR noise: dots and bullets scattered through scanned text ("KURIAN,· J.:")
_OCR_DOTS = re.compile(r"\s*[·•]+\s*")
# Judges' names as OCR garbles them in these volumes
_NAME_FIXES = {
    "Cllandrachud": "Chandrachud",
    "Kai~asam": "Kailasam",
    "Snah": "Shah",
    "Mukrerjea": "Mukherjea",
    "R. Nariman": "R. F. Nariman",
    "R.F. Nariman": "R. F. Nariman",
}
# The bench's joint order after separate opinions (Puttaswamy): not any one judge's text.
_COURT_ORDER = re.compile(r"^\W*ORDER\s+OF\s+THE\s+COURT\b")
COURT_ORDER_AUTHOR = "Order of the Court"
_PARA_NUMBER = re.compile(r"^\W{0,2}(\d{1,3})\.\s+\S")
# Last line of many reports: the editor's initials and the result, e.g.
# "Kalpana K. Tripathy Petitions disposed of."
_DISPOSAL = re.compile(
    r"\b(?:Appeals?|Petitions?|Reference|Suits?|Matters?|Applications?)\s+(?:\w+\s+){0,2}?"
    r"(?:allowed|dismissed|disposed\s*-?\s*of|answered|ordered)\W*$",
    re.IGNORECASE,
)
_COUNSEL = re.compile(r"^\W*(?:Agents?|Advocates?|Solicitors?|Counsel)\b[^.]{0,40}\bfor\b", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.?!;:])\s+(?=[\"“‘(A-Z0-9])")
_SENTENCE_END = (".", ";", ":", "?", "!", "—", '"', "”", "'", "’")


@dataclass
class JLine:
    page: int  # S.C.R. page number
    x0: float
    x1: float
    top: float
    text: str
    indent: float  # x0 - the page's body left edge
    gap_right: float  # body right edge - x1: large for the last line of a paragraph


@dataclass
class Paragraph:
    page: int
    page_end: int
    text: str
    opinion: int  # 0-based index of the opinion it belongs to
    para_no: str | None = None


@dataclass
class Opinion:
    author: str | None
    first_page: int


@dataclass
class ParsedJudgment:
    paragraphs: list[Paragraph]
    opinions: list[Opinion]
    start_page: int
    end_page: int
    kept_chars: int
    page_chars: int
    margin_tokens_dropped: int = 0
    notes: list[str] = field(default_factory=list)


def _cluster_lines(words: list[dict], tol: float = 3.0) -> list[list[dict]]:
    lines: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if lines and abs(lines[-1][0]["top"] - w["top"]) <= tol:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def read_lines(pdf_path: Path, first_page: int) -> tuple[list[JLine], int, int]:
    """Body lines of every page, without running headers, margin letters or footnotes.

    Returns the lines, the number of characters on the pages and the number of margin
    tokens dropped.
    """
    out: list[JLine] = []
    page_chars = dropped = 0
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            scr_page = first_page + i
            words = page.extract_words(extra_attrs=["size"], use_text_flow=False)
            words = [w for w in words if w["text"].replace("\ufffd", "").strip()]
            if not words:
                continue
            page_chars += sum(len(w["text"]) for w in words)
            size = median(w["size"] for w in words)
            words = [w for w in words if w["size"] >= 0.87 * size]  # footnotes are smaller
            lines = _cluster_lines(words)
            if lines and _HEADER.search(" ".join(w["text"] for w in lines[0])):
                lines = lines[1:]
            while lines and _is_running_author(" ".join(w["text"] for w in lines[0])):
                lines = lines[1:]

            def core(line: list[dict]) -> list[dict]:
                return [w for w in line if not _MARGIN_TOKEN.match(w["text"])] or line

            starts = [round(core(ln)[0]["x0"] / 2) * 2 for ln in lines if len(ln) >= 4]
            ends = sorted(core(ln)[-1]["x1"] for ln in lines if len(ln) >= 4)
            if not starts:
                continue
            left = Counter(starts).most_common(1)[0][0]
            right = ends[int(0.9 * (len(ends) - 1))]
            for n, line in enumerate(lines):
                if n < 2:
                    text = " ".join(w["text"] for w in line)
                    if _HEADER_FRAGMENT.search(text):
                        cleaned = _HEADER_FRAGMENT.sub(" ", text).split()
                        line = [w for w in line if w["text"] in cleaned]
                        if not "".join(w["text"] for w in line).strip(" .,;:[]()"):
                            continue
                kept = [
                    w
                    for w in line
                    if not (
                        _MARGIN_TOKEN.match(w["text"])
                        and (w["x0"] < left - 5 or w["x0"] > right + 3)
                    )
                ]
                dropped += len(line) - len(kept)
                if not kept:
                    continue
                text = " ".join(w["text"] for w in kept).replace("\ufffd", "").strip()
                text = re.sub(r"\s{2,}", " ", text)
                if not text:
                    continue
                out.append(
                    JLine(
                        page=scr_page,
                        x0=kept[0]["x0"],
                        x1=kept[-1]["x1"],
                        top=kept[0]["top"],
                        text=text,
                        indent=kept[0]["x0"] - left,
                        gap_right=right - kept[-1]["x1"],
                    )
                )
    return out, page_chars, dropped


_TITLE_HEAD = re.compile(r"v[.:]\s")  # "JACOB MATHEWv. STATE 339": OCR may drop the space


def _clean_page_tops(lines: list[JLine]) -> list[JLine]:
    """Running headers that read_lines missed because OCR put a stray mark above them:
    "I I 886 SUPREME COURT REPORTS (2017] 9 S.C.R.", "JUSTICE KS PUTTASWAMY v. UNION OF
    INDIA 757", "[R. F. NARIMAN, J.]". Only the first three lines of a page are checked."""
    out: list[JLine] = []
    seen: Counter[int] = Counter()
    for ln in lines:
        seen[ln.page] += 1
        if "SUPREME COURT REPORTS" in ln.text.upper() and len(ln.text) < 70:
            continue  # a running header, wherever OCR put it on the page
        if seen[ln.page] <= 3:
            text = ln.text
            letters = [c for c in text if c.isalpha()]
            upper = sum(c.isupper() for c in letters) / max(len(letters), 1)
            if len(letters) < 3 or "SUPREME COURT REPORTS" in text or _is_running_author(text):
                continue
            if _TITLE_HEAD.search(text) and upper > 0.7 and len(text) < 90:
                continue
            # the page number left over from a header: "315 The referring Bench ..."
            text = re.sub(rf"^\W*{ln.page}\b\W*(?=\S)|\s+{ln.page}\W*$", "", text).strip()
            if not text:
                continue
            if text != ln.text:
                ln = _with_text(ln, text)
            if _HEADER_FRAGMENT.search(text):
                text = re.sub(r"\s{2,}", " ", _HEADER_FRAGMENT.sub(" ", text)).strip()
                if len([c for c in text if c.isalpha()]) < 3:
                    continue
                ln = _with_text(ln, text)
        out.append(ln)
    return out


def find_start(lines: list[JLine]) -> int:
    """Index of the first line of the court's text (after the headnote). The marker may
    run over two lines; text after it on the same line is kept."""
    for k in range(len(lines)):
        head = lines[k].text
        joined = head + " " + (lines[k + 1].text if k + 1 < len(lines) else "")
        m = _START.search(joined)
        if not m or m.start() >= len(head):
            continue
        if m.end() <= len(head):
            rest, at = head[m.end():], k
        else:
            rest, at = joined[m.end():], k + 1
        if rest.strip():
            lines[at] = _with_text(lines[at], rest.strip())
            return at
        return at + 1
    for k, line in enumerate(lines):
        if _JUDGMENT_HEADING.match(line.text):
            return k + 1
    raise ValueError("no 'The Judgment ... was delivered' line: cannot tell the headnote from the judgment")


def _trim_end(body: list[JLine]) -> list[JLine]:
    """Drop what the reporter adds after the judgment: "Appeal allowed.", the editor's
    initials, "Agent for the respondent: ...", and stray marks."""
    tail = max(len(body) - 10, 0)
    for k in range(tail, len(body)):
        text = body[k].text
        if _COUNSEL.match(text) or (len(text) < 70 and _DISPOSAL.search(text)
                                    and not re.search(r"\b(?:are|is|be|stand|shall)\b", text)):
            body = body[:k]
            break
    while body and len(re.findall(r"[A-Za-z]", body[-1].text)) < 3:
        body = body[:-1]
    return body


def _with_text(line: JLine, text: str) -> JLine:
    return JLine(line.page, line.x0, line.x1, line.top, text, line.indent, line.gap_right)


def _is_running_author(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return (
        len(text) < 50
        and bool(_RUNNING_AUTHOR.search(text))
        and len(letters) >= 4
        and sum(c.isupper() for c in letters) / len(letters) > 0.7
    )


def _opinion_author(text: str, name_only: bool = False) -> str | None:
    if name_only and ("[" in text or "]" in text):
        return None
    m = (_OPINION_ONLY if name_only else _OPINION).match(text)
    if not m:
        return None
    name = m.group("name").strip()
    letters = [c for c in name if c.isalpha()]
    if len(letters) < 3 or sum(c.isupper() for c in letters) / len(letters) < 0.7:
        return None  # judge headings are in capitals; "Kania, C.J., held" is not one
    if re.search(r"\b(?:AND|THE|OF|IN|ON|BY)\b", name):
        return None
    title = re.sub(r"[\s.,]", "", m.group("title")).upper()
    title = {"J": "J.", "CJ": "C.J.", "CJI": "CJI"}.get(title, title)
    name = _title_name(name.rstrip(" ,."))
    for wrong, right in _NAME_FIXES.items():
        name = re.sub(rf"(?<![\w.]){re.escape(wrong)}\b", right, name)
    return f"{name}, {title}"


def _title_name(name: str) -> str:
    def fix(word: str) -> str:
        if re.fullmatch(r"(?:[A-Z]\.)+", word):
            return word
        return word[:1].upper() + word[1:].lower()

    return " ".join(fix(w) for w in re.sub(r"^PER\s+", "", name).split())


def _starts_paragraph(line: JLine, prev: JLine | None) -> bool:
    if prev is None:
        return True
    if _PARA_NUMBER.match(line.text) and line.indent > 6:
        return True
    if line.text[:1].islower():
        return False  # continues a sentence, whatever its indent (scan skew, margin words)
    if line.indent > 8 and line.indent >= prev.indent + 8:
        return True  # first-line indent
    ended = prev.text.rstrip().endswith(_SENTENCE_END)
    return ended and prev.gap_right > 40 and line.indent > 4


def _split_at_pages(lines: list[JLine]) -> list[list[JLine]]:
    """Break a paragraph that runs over a page turn at the first sentence end on the new
    page, so text is anchored to the page it is printed on (a chunk ID names a page) and
    no sentence is cut in two."""
    pieces = [[lines[0]]]
    for prev, line in pairwise(lines):
        if line.page != pieces[-1][0].page and prev.text.rstrip().endswith((".", "?", "!", ":", ";")):
            pieces.append([line])
        else:
            pieces[-1].append(line)
    return pieces


def _join(lines: list[str]) -> str:
    text = lines[0]
    for nxt in lines[1:]:
        if text.endswith("-") and nxt[:1].islower():
            text = text[:-1] + "\x00" + nxt  # resolved later against the vocabulary
        else:
            text += " " + nxt
    return text


def _resolve_hyphens(paragraphs: list[Paragraph]) -> None:
    """'communica-' + 'tion' -> 'communication', but 'self-' + 'defence' stays hyphenated
    when the judgment itself writes 'self-defence'."""
    vocab = Counter(
        w.lower() for p in paragraphs for w in re.findall(r"[A-Za-z]+", p.text.replace("\x00", " "))
    )
    joined = re.compile(r"([A-Za-z]+)\x00([a-z]+)")
    for p in paragraphs:
        p.text = joined.sub(
            lambda m: m.group(1) + m.group(2)
            if vocab[(m.group(1) + m.group(2)).lower()] or not vocab[m.group(2)]
            else f"{m.group(1)}-{m.group(2)}",
            p.text,
        ).replace("\x00", "-")


def _reader_fingerprint() -> bytes:
    parts = [inspect.getsource(f) for f in (read_lines, _cluster_lines, _is_running_author)]
    parts += [r.pattern for r in (_HEADER, _MARGIN_TOKEN, _RUNNING_AUTHOR, _HEADER_FRAGMENT)]
    return "\n".join(parts).encode()


def read_lines_cached(pdf_path: Path, first_page: int, cache_dir: Path | None) -> tuple:
    """read_lines is slow on large scanned volumes; cache its result per PDF. The key
    covers the PDF and the code that reads it, so changing either invalidates the cache."""
    if cache_dir is None:
        return read_lines(pdf_path, first_page)
    key = hashlib.sha256(pdf_path.read_bytes() + _reader_fingerprint()).hexdigest()[:24]
    cached = cache_dir / f"{pdf_path.stem}-{key}.pkl"
    if cached.exists():
        return pickle.loads(cached.read_bytes())
    result = read_lines(pdf_path, first_page)
    cache_dir.mkdir(parents=True, exist_ok=True)
    for old in cache_dir.glob(f"{pdf_path.stem}-*.pkl"):
        old.unlink()
    cached.write_bytes(pickle.dumps(result))
    return result


def parse(pdf_path: Path, first_page: int, cache_dir: Path | None = None) -> ParsedJudgment:
    lines, page_chars, dropped = read_lines_cached(pdf_path, first_page, cache_dir)
    lines = [_with_text(ln, _OCR_DOTS.sub(" ", ln.text).strip()) for ln in lines]
    lines = _clean_page_tops([ln for ln in lines if ln.text])
    try:
        start = find_start(lines)
    except ValueError as e:
        raise ValueError(f"{pdf_path.name}: {e}") from None
    body = lines[start:]
    body = _trim_end(body)
    if not body:
        raise ValueError(f"{pdf_path.name}: no judgment text after the headnote")

    opinions: list[Opinion] = []
    paragraphs: list[Paragraph] = []
    buf: list[JLine] = []

    def flush() -> None:
        if not buf:
            return
        for k, piece in enumerate(_split_at_pages(buf)):
            text = _join([ln.text for ln in piece])
            m = _PARA_NUMBER.match(text) if k == 0 else None
            paragraphs.append(
                Paragraph(
                    page=piece[0].page,
                    page_end=piece[-1].page,
                    text=text,
                    opinion=max(len(opinions) - 1, 0),
                    para_no=m.group(1) if m else None,
                )
            )
        buf.clear()

    prev: JLine | None = None
    if not (_opinion_author(body[0].text, name_only=True) or _opinion_author(body[0].text)
            or _UNNAMED_OPINION.match(body[0].text)):
        opinions.append(Opinion(author=None, first_page=body[0].page))
    for line in body:
        author = _opinion_author(line.text, name_only=True)
        at_start = prev is None or _starts_paragraph(line, prev) or prev.gap_right > 40
        if at_start and _COURT_ORDER.match(line.text):
            author = COURT_ORDER_AUTHOR
        if not author and at_start:
            author = _opinion_author(line.text)
        if author or (at_start and _UNNAMED_OPINION.match(line.text)):
            flush()
            opinions.append(Opinion(author=author, first_page=line.page))
        elif _starts_paragraph(line, prev):
            flush()
        buf.append(line)
        prev = line
    flush()
    if not opinions:
        opinions.append(Opinion(author=None, first_page=body[0].page))
    opinions, paragraphs = _fold_fragments(opinions, paragraphs)
    paragraphs = [p for p in paragraphs if not _is_junk(p.text)]
    _resolve_hyphens(paragraphs)
    for p in paragraphs:
        p.text = re.sub(r"\s{2,}", " ", p.text).strip()
    return ParsedJudgment(
        paragraphs=[p for p in paragraphs if p.text],
        opinions=opinions,
        start_page=body[0].page,
        end_page=body[-1].page,
        kept_chars=sum(len(p.text.replace(" ", "")) for p in paragraphs),
        page_chars=page_chars,
        margin_tokens_dropped=dropped,
    )


_SCR_TAG = re.compile(r"^\W*S\.?\s?C\.?\s?R\.?\W*\d*\W*$")


def _is_junk(text: str) -> bool:
    """OCR debris and stray page tags: "-.- -r r I", "***** '", "S.C.R. 451."."""
    return len(re.findall(r"[A-Za-z]", text)) < 6 or bool(_SCR_TAG.match(text))


def _fold_fragments(
    opinions: list[Opinion], paragraphs: list[Paragraph]
) -> tuple[list[Opinion], list[Paragraph]]:
    """A few lines with no author right before a named opinion ("TABLE OF CONTENTS",
    "A pensive preface:", "JUDGMENT OF THE CHIEF JUSTICE ...") belong to that opinion."""
    size = Counter()
    for p in paragraphs:
        size[p.opinion] += len(p.text)
    target = list(range(len(opinions)))
    for i in range(len(opinions) - 2, -1, -1):
        nxt = opinions[i + 1]
        if (opinions[i].author is None and nxt.author and size[i] < 400
                and nxt.first_page - opinions[i].first_page <= 1):
            target[i] = target[i + 1]
    keep = sorted(set(target))
    new_index = {old: keep.index(target[old]) for old in range(len(opinions))}
    for p in paragraphs:
        p.opinion = new_index[p.opinion]
    folded = [opinions[k] for k in keep]
    for k, op in zip(keep, folded):
        first = min(i for i in range(len(opinions)) if target[i] == k)
        op.first_page = opinions[first].first_page
    return folded, paragraphs


def name_unnamed(parsed: ParsedJudgment, authors: dict[int, str], doc: str) -> None:
    """Fill in authors OCR lost, from the config. Every listed page must match an unnamed
    opinion, so a parser change that moves an opinion start is noticed."""
    for page, author in authors.items():
        hits = [o for o in parsed.opinions if o.author is None and o.first_page == page]
        if len(hits) != 1:
            raise ValueError(f"{doc}: no unnamed opinion starting on p. {page} for {author}")
        hits[0].author = author


def _attach_short(parts: list[list[str]], min_chars: int = 120) -> list[list[str]]:
    """A part that is only a heading ("B. The Reference") joins the text after it (or,
    at the end, the text before it), even if that takes the chunk a little over the limit."""
    out: list[list[str]] = []
    carry: list[str] = []
    for part in parts:
        part = carry + part
        carry = []
        if len("\n".join(part)) < min_chars:
            carry = part
        else:
            out.append(part)
    if carry:
        if out:
            out[-1].extend(carry)
        else:
            out.append(carry)
    return out


def _split_long(text: str, max_chars: int) -> list[str]:
    """A paragraph longer than max_chars, packed back into sentence runs."""
    if len(text) <= max_chars:
        return [text]
    sentences = _SENTENCE.split(text)
    return [" ".join(part) for part in pack_paragraphs(sentences, max_chars)]


def to_chunks(parsed: ParsedJudgment, doc: str, meta: dict, max_chars: int) -> list[Chunk]:
    """Group paragraphs by (start page, opinion) and pack each group into chunks."""
    groups: dict[tuple[int, int], list[Paragraph]] = {}
    for p in parsed.paragraphs:
        groups.setdefault((p.page, p.opinion), []).append(p)
    # A page whose only new text is a line or two ("No costs.") joins the page before,
    # in the same opinion, instead of making a chunk of its own.
    merged: dict[tuple[int, int], list[Paragraph]] = {}
    for key, paras in groups.items():
        last = next(reversed(merged), None)
        if last and last[1] == key[1] and sum(len(p.text) for p in paras) < 200:
            merged[last].extend(paras)
        else:
            merged[key] = list(paras)
    groups = merged
    chunks: list[Chunk] = []
    ordinal: Counter[int] = Counter()
    for (page, op), paras in groups.items():
        units: list[tuple[str, Paragraph]] = [
            (piece, p) for p in paras for piece in _split_long(p.text, max_chars)
        ]
        texts = [u[0] for u in units]
        packed = _attach_short(pack_paragraphs(texts, max_chars))
        i = 0
        for part in packed:
            members = [units[j][1] for j in range(i, i + len(part))]
            i += len(part)
            ordinal[page] += 1
            nums = [m.para_no for m in members if m.para_no]
            chunks.append(
                Chunk(
                    id=f"{doc}-pg{page}-{ordinal[page]}",
                    act="SC",
                    unit="judgment",
                    section=None,
                    title=meta["name"],
                    doc=doc,
                    citation=meta["citation"],
                    decided=meta["decided"],
                    opinion_by=parsed.opinions[op].author,
                    paras=list(dict.fromkeys(nums)),
                    text="\n".join(part),
                    page_start=page,
                    page_end=max(m.page_end for m in members),
                )
            )
    return chunks
