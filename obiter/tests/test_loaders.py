"""Unit tests for the India Code record loader and the inline-PDF parser."""

import json

import pytest

from obiter.ingest import indiacode
from obiter.ingest.inline_pdf import _REPEALED_STUB, PdfLine, parse_sections, parse_toc

HR = '<br/><hr style="border: none;"/> '


def test_html_to_paragraphs_cleans_markup():
    html = (
        '<span style="margin-left: 15px;"></span>In this Act, unless the context otherwise '
        f"requires,---{HR}<span></span> (1) &quot;advertisement&quot; means<sup>1</sup> any"
        f" publicity in <sup>2</sup>[India ];{HR}"
    )
    assert indiacode.html_to_paragraphs(html) == [
        "In this Act, unless the context otherwise requires,—",
        '(1) "advertisement" means any publicity in [India];',
    ]


def record(number, title, html, order, footnote=None):
    return {
        "section_number": number,
        "order": str(order),
        "title": title,
        "html": html,
        "footnote_html": footnote,
    }


def test_indiacode_load_sections(tmp_path):
    records = [
        record("2", "Definitions.", f"In this Act,—{HR}(a) “x” means a thing that is long.", 2),
        record("1", "Short title.", "This Act may be called the Test Act, 2000.", 1),
        record("3", "Repealed..", "[Repealed.]", 3),
        record(
            "3A",
            "Omitted.",
            "<sup>1</sup> <b>[3A. Real heading of the section.</b>--Any person who does a thing.",
            4,
            footnote="<sup>1</sup>. Struck down by the Supreme Court.",
        ),
        record(None, "SCHEDULE.", "not a section", 9),
    ]
    path = tmp_path / "act.json"
    path.write_text(json.dumps(records), encoding="utf-8")

    sections, skipped = indiacode.load_sections(path)
    assert [s.number for s in sections] == ["1", "2", "3A"]
    assert skipped == ["3"]
    assert sections[1].paragraphs == ["In this Act,—", "(a) “x” means a thing that is long."]
    assert sections[2].title == "Real heading of the section"
    assert sections[2].notes == "Struck down by the Supreme Court."
    assert indiacode.check_numbering(["1", "2", "3A"], ["3"]) == []
    assert indiacode.check_numbering(["1", "3"], []) == [2]


@pytest.mark.parametrize(
    "text",
    [
        "13. [Definition of “Queen”.] Omitted by the A. O. 1950.",
        "[216B. Definition of “harbour” in sections 212, 216 and 216A.] Rep. by Act 8 of 1942.",
        "161 to 165A. Rep. by the Prevention of Corruption Act, 1988 (49 of 1988), s. 31.",
        "31. [Compulsory acquisition of property.].—Omitted by the Constitution (Forty-fourth",
    ],
)
def test_repealed_stub_patterns(text):
    assert _REPEALED_STUB.match(text)


def test_real_section_is_not_a_stub():
    assert not _REPEALED_STUB.match("[4. Extension of Code.—The provisions [of this Code] apply")


def line(top, x0, text, x1=540.0, page=1):
    return PdfLine(page=page, top=top, x0=x0, x1=x1, text=text)


def test_parse_toc_and_sections():
    toc = parse_toc(
        [line(1, 72, "CHAPTER I"), line(2, 72, "1. Title."), line(3, 72, "2. Repealed thing."),
         line(4, 72, "2A. Inserted.")],
        None,
        None,
    )
    assert toc == ["1", "2", "2A"]

    body = [
        line(10, 276, "CHAPTER I", x1=336),
        line(20, 160, "O O H B", x1=452),  # garbled small-caps heading: must not leak
        line(30, 90, "1. Title and extent of operation of"),
        line(40, 72, "the Code.—This Act shall be called the Test Code."),
        line(50, 108, "(a) a clause that runs on to"),
        line(60, 72, "the next line."),
        line(70, 279, "Illustrations", x1=333),
        line(80, 90, "2. [Old thing.] Rep. by Act 1 of 1900."),
        line(90, 94, "[2A Inserted thing.—Text of an inserted section.]"),  # no dot after 2A
        line(100, 72, "a long continuation line that sets the left margin of the page body"),
    ]
    sections, repealed = parse_sections(body, toc, None, {"I": "Introduction"})
    assert [s.number for s in sections] == ["1", "2A"]
    assert repealed == ["2"]
    s1 = sections[0]
    assert s1.title == "Title and extent of operation of the Code"
    assert s1.chapter_title == "Introduction"
    assert s1.paragraphs == [
        "1. Title and extent of operation of the Code.—This Act shall be called the Test Code.",
        "(a) a clause that runs on to the next line.",
        "Illustrations",
    ]
    assert sections[1].title == "Inserted thing"


def test_parse_sections_fails_when_a_section_is_missing():
    body = [line(10, 90, "1. Only.—Text."), line(20, 72, "continuation of the margin line")]
    with pytest.raises(ValueError, match="not found"):
        parse_sections(body, ["1", "2"], None)


# --- Supreme Court judgments ------------------------------------------------------------

from obiter.ingest import judgments as J


def jline(text, page=1, indent=0.0, gap=0.0):
    return J.JLine(page=page, x0=50 + indent, x1=300, top=0, text=text, indent=indent, gap_right=gap)


def test_judgment_start_after_marker_on_two_lines():
    lines = [
        jline("Held: s. 66A is violative of Article 19(1)(a). Two judgments were delivered."),
        jline("The Judgment of the Court", indent=12),
        jline("was delivered by", gap=200),
        jline("R. F. NARIMAN, J. 1. This batch of writ petitions", indent=12),
    ]
    assert J.find_start(lines) == 3


def test_judgment_start_with_text_on_the_same_line():
    lines = [jline("1953. November 16. The Judgment of the Court was delivered by MUKHERJEA J.-The facts")]
    assert J.find_start(lines) == 0
    assert lines[0].text == "MUKHERJEA J.-The facts"


def test_headnote_wording_is_not_a_start():
    with pytest.raises(ValueError):
        J.find_start([jline("Two judgments (4:2) were delivered. Majority took the view")])


def test_opinion_authors():
    assert J._opinion_author("R. F. NARIMAN, J. 1. This batch") == "R. F. Nariman, J."
    assert J._opinion_author("SANJAY KISHAN KAUL, .J ..", name_only=True) == "Sanjay Kishan Kaul, J."
    assert J._opinion_author("J.S. KHEHAR, CJI", name_only=True) == "J.S. Khehar, CJI"
    assert J._opinion_author("Kania, C.J., held that the right") is None  # not in capitals
    assert J._opinion_author("[R. F. NARIMAN, J.]", name_only=True) is None  # running header
    assert J._is_running_author("[DR. D. Y. CHANDRACHUD, J.]")
    assert J._is_running_author("IR. F. NARIMAN, J.]")  # OCR read "[" as "I"
    assert not J._is_running_author("the appellant, J. Singh, argued")


def test_reporter_lines_trimmed_at_the_end():
    body = [jline("the decree of the High Court is set aside."), jline("Appeal allowed."),
            jline("Agent for the respondent No. 1: R.R. Biswas."), jline("·- J")]
    assert [ln.text for ln in J._trim_end(body)] == ["the decree of the High Court is set aside."]
    court = [jline("All pending Applications, if any, are accordingly disposed of.")]
    assert J._trim_end(court) == court  # the court's own last sentence stays


def test_lowercase_line_continues_paragraph():
    prev = jline("respondent in this appeal, is the owner of a large tract")
    assert not J._starts_paragraph(jline("land situated in the vicinity", indent=14), prev)
    assert J._starts_paragraph(jline("To appreciate the merits", indent=12), jline("of it.", gap=200))
    assert J._starts_paragraph(jline("52. The U.S. Supreme Court", indent=35), jline("struck down", gap=0))


def test_hyphens_joined_only_when_the_judgment_uses_the_joined_word():
    paras = [J.Paragraph(1, 1, "communica\x00tion and self\x00defence", 0),
             J.Paragraph(1, 1, "communication, self-defence", 0)]
    J._resolve_hyphens(paras)
    assert paras[0].text == "communication and self-defence"


def test_judgment_chunks_anchored_to_pages():
    paras = [J.Paragraph(981, 981, "R. F. NARIMAN, J. 1. This batch " + "a" * 900, 0, "1"),
             J.Paragraph(981, 982, "2. Second " + "b" * 900, 0, "2"),
             J.Paragraph(981, 981, "3. Third " + "c" * 900, 0, "3"),
             J.Paragraph(982, 982, "4. Fourth paragraph " + "d" * 250, 0, "4"),
             J.Paragraph(982, 982, "DISSENT, J. I differ.", 1, None)]
    parsed = J.ParsedJudgment(paras, [J.Opinion("R. F. Nariman, J.", 981), J.Opinion("Dissent, J.", 982)],
                              981, 982, 0, 0)
    meta = {"name": "A v. B", "citation": "[2015] 5 S.C.R. 963", "decided": "2015-03-24"}
    chunks = J.to_chunks(parsed, "SC-2015-a", meta, max_chars=2000)
    assert [c.id for c in chunks] == ["SC-2015-a-pg981-1", "SC-2015-a-pg981-2",
                                      "SC-2015-a-pg982-1", "SC-2015-a-pg982-2"]
    assert chunks[0].paras == ["1"] and chunks[1].paras == ["2", "3"]  # balanced: 1 | 2+3
    assert chunks[1].page_end == 982  # paragraph 2 runs onto the next page
    assert [c.opinion_by for c in chunks[2:]] == ["R. F. Nariman, J.", "Dissent, J."]
