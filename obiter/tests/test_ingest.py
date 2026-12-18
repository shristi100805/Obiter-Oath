"""Unit tests for extraction and chunking. They use hand-built lines, so they run
without the PDF (e.g. in CI). The PDF-based check is in test_bns_corpus.py."""

from obiter.ingest.chunk import _title_case, is_centered, pack_paragraphs, parse_sections, to_chunks
from obiter.ingest.extract import Line, Region, classify, clean_text


def body(page, top, x0, text, x1=478.0):
    return Line(page=page, top=top, x0=x0, x1=x1, text=text, region=Region.BODY)


def title(page, top, text, x0=58.0):
    return Line(page=page, top=top, x0=x0, x1=105.0, text=text, region=Region.TITLE)


def test_clean_text_restores_lost_spaces():
    assert clean_text("20.Nothing is an offence") == "20. Nothing is an offence"
    assert clean_text("(b)the doing of anything") == "(b) the doing of anything"
    assert clean_text("(5)The provisions") == "(5) The provisions"
    # references inside a sentence are left alone
    assert clean_text("section 2(1) applies") == "section 2(1) applies"


def test_classify_margins_by_page_parity():
    # even page: titles on the left, cross-references on the right
    assert classify(58, 105, page_number=12) == Region.TITLE
    assert classify(490, 530, page_number=12) == Region.XREF
    # odd page: the other way round
    assert classify(487, 536, page_number=61) == Region.TITLE
    assert classify(58, 105, page_number=61) == Region.XREF
    # a margin word that runs into the body column is still margin
    assert classify(90, 116, page_number=16) == Region.TITLE
    assert classify(118, 478, page_number=16) == Region.BODY


def test_parse_sections_titles_chapters_and_continuations():
    lines = [
        body(2, 60, 274, "CHAPTER II", x1=322),
        body(2, 70, 131, "OF PUNISHMENTS AND OTHER THINGS", x1=464),
        body(2, 84, 142, "1. Whoever cheats shall be punished with"),
        title(2, 85, "Punishment for"),
        title(2, 95, "cheating."),
        body(2, 96, 118, "imprisonment.", x1=200),
        body(2, 110, 166, "(a) anything duly done or"),
        body(2, 122, 166, "suffered thereunder; or"),  # indented continuation
        body(2, 140, 271, "Illustration.", x1=324),
        body(2, 160, 142, "2. Nothing is an offence."),
        title(2, 161, "Act of a child."),
        body(2, 180, 142, "103, 105, 307 are listed here"),  # not a section start
        body(3, 200, 142, "—————", x1=200),
    ]
    sections = parse_sections(lines, expected_sections=2)
    assert [s.number for s in sections] == [1, 2]
    s1, s2 = sections
    assert s1.title == "Punishment for cheating"
    assert s2.title == "Act of a child"
    assert s1.chapter == "II" and s1.chapter_title == "Of Punishments and Other Things"
    assert s1.paragraphs == [
        "1. Whoever cheats shall be punished with imprisonment.",
        "(a) anything duly done or suffered thereunder; or",
        "Illustration.",
    ]
    assert "—————" not in " ".join(s2.paragraphs)
    assert s2.paragraphs[-1].startswith("103, 105")


def test_long_sections_split_at_subsections():
    lines = [
        body(1, 84, 142, "1. (1) First part " + "x " * 30),
        body(1, 100, 142, "(2) Second part " + "y " * 30),
        body(1, 120, 166, "(a) clause of the second part"),
        body(1, 140, 142, "(3) Third part"),
        body(1, 160, 142, "2. Short section."),
    ]
    chunks = to_chunks(parse_sections(lines, 2), act="T", max_chars=110)
    assert [c.id for c in chunks] == ["T-s1(1)", "T-s1(2)", "T-s1(3)", "T-s2"]
    assert "(a) clause" in chunks[1].text


def test_pack_paragraphs_balances_parts_and_never_cuts():
    paras = ["a" * 1000, "b" * 1000, "c" * 700, "d" * 80]  # 2,783 chars with newlines
    parts = pack_paragraphs(paras, max_chars=2500)
    assert [len("\n".join(p)) for p in parts] == [1000, 1782]  # balanced, no tiny tail
    assert [p for part in parts for p in part] == paras
    assert pack_paragraphs(["x" * 3000], 2500) == [["x" * 3000]]  # too long alone: kept whole
    assert pack_paragraphs(["short"], 2500) == [["short"]]


def test_long_section_without_subsections_gets_parts():
    lines = [body(1, 84 + 20 * i, 142, f"{'1. ' if i == 0 else ''}Paragraph {i} " + "w " * 40)
             for i in range(4)]
    chunks = to_chunks(parse_sections(lines, 1), act="T", max_chars=200)
    assert [c.id for c in chunks] == ["T-s1-p1", "T-s1-p2"]
    assert [c.part for c in chunks] == [1, 2]


def test_helpers():
    assert _title_case("OF OFFENCES AGAINST THE STATE") == "Of Offences against the State"
    assert is_centered(body(1, 0, 271, "Illustrations.", x1=324))
    assert not is_centered(body(1, 0, 118, "rupees.", x1=147))
