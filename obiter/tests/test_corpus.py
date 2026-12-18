"""Checks on the real corpus. Skipped when the processed chunks aren't built
(run: python -m obiter.ingest.fetch && python -m obiter.ingest.build)."""

import re
from collections import defaultdict

import pytest

from obiter.config import CHUNKS_PATH, JUDGMENTS

pytestmark = pytest.mark.skipif(not CHUNKS_PATH.exists(), reason="corpus not built")

ID_PATTERN = re.compile(
    r"((BNS|IPC|ICA|ITA|CPA)-s|COI-a)\d+[A-Z]*(\(\d+\))?(-p\d+)?"
    r"|SC-\d{4}-[a-z0-9-]+-pg\d+-\d+"
)


@pytest.fixture(scope="module")
def chunks():
    from obiter.ingest.build import load_chunks

    return load_chunks()


@pytest.fixture(scope="module")
def by_id(chunks):
    return {c.id: c for c in chunks}


@pytest.fixture(scope="module")
def sections(chunks):
    out = defaultdict(set)
    for c in chunks:
        if c.act != "SC":
            out[c.act].add(c.section)
    return out


@pytest.fixture(scope="module")
def judgments(chunks):
    out = defaultdict(list)
    for c in chunks:
        if c.act == "SC":
            out[c.doc].append(c)
    return out


def test_all_six_acts_present(sections):
    assert set(sections) == {"BNS", "IPC", "COI", "ICA", "ITA", "CPA"}


def test_section_counts(sections):
    assert sections["BNS"] == {str(n) for n in range(1, 359)}
    assert sections["CPA"] == {str(n) for n in range(1, 108)}
    assert len(sections["IPC"]) == 547
    assert len(sections["COI"]) == 27
    assert len(sections["ICA"]) == 192
    assert len(sections["ITA"]) == 110


def test_ids_unique_and_well_formed(chunks):
    ids = [c.id for c in chunks]
    assert len(ids) == len(set(ids))
    bad = [i for i in ids if not ID_PATTERN.fullmatch(i)]
    assert not bad, bad[:10]


def test_every_chunk_has_title_and_text(chunks):
    assert all(c.title for c in chunks)
    assert all(len(c.text) >= 40 for c in chunks)


def test_known_sections(by_id):
    assert by_id["BNS-s103"].title == "Punishment for murder"
    assert by_id["BNS-s318(1)-p1"].title == "Cheating"
    assert by_id["IPC-s302"].title == "Punishment for murder"
    assert by_id["IPC-s420"].title == "Cheating and dishonestly inducing delivery of property"
    assert by_id["IPC-s498A"].chapter == "XXA"
    assert by_id["COI-a21"].title == "Protection of life and personal liberty"
    assert by_id["COI-a21A"].title == "Right to education"
    assert by_id["COI-a14"].chapter_title == "Fundamental Rights: Right to Equality"
    assert by_id["ICA-s10"].title == "What agreements are contracts"
    assert by_id["ITA-s43A"].title == "Compensation for failure to protect data"
    assert "struck down" in by_id["ITA-s66A"].notes
    assert by_id["CPA-s2(7)"].text.startswith("(7)")


def test_repealed_sections_left_out(sections):
    # Sale of Goods Act 1930 and Partnership Act 1932 took over these Contract Act sections
    assert not {str(n) for n in range(76, 124)} & sections["ICA"]
    assert not {"13", "15", "16"} & sections["IPC"]
    assert not {"31", "31D", "32A"} & sections["COI"]


def test_no_page_furniture_in_text(chunks):
    furniture = re.compile(
        r"GAZETTE|IND\dIA|_{5}|UPLOADED|MINTO ROAD|THE CONSTITUTION OF INDIA|CHAPTER [IVX]|"
        r"\b[A-Z] [A-Z] [A-Z] [A-Z]\b|<[a-z]+[ />]|�"
    )
    bad = [c.id for c in chunks if c.act != "SC" and furniture.search(c.text)]
    assert not bad, bad[:10]


def test_every_judgment_present(judgments):
    assert set(judgments) == {j.doc_id for j in JUDGMENTS}
    for doc, cs in judgments.items():
        assert all(c.citation and c.decided and c.page_start for c in cs), doc
        assert all(c.id.startswith(f"{doc}-pg{c.page_start}-") for c in cs), doc


def test_judgment_text_is_the_courts_not_the_headnote(judgments):
    first = judgments["SC-2015-shreya-singhal"][0]
    assert first.text.startswith("R. F. NARIMAN, J. 1. This batch of writ petitions")
    assert first.page_start == 981  # the headnote runs from p. 963
    last = judgments["SC-2015-shreya-singhal"][-1]
    assert "struck down in its entirety" in last.text


def test_opinions_attributed(judgments):
    authors = {c.opinion_by for c in judgments["SC-2017-puttaswamy"]}
    assert {"Dr. D. Y. Chandrachud, J.", "S. A. Bobde, J.", "Abhay Manohar Sapre, J.",
            "Sanjay Kishan Kaul, J.", "Chelameswar, J."} <= authors
    assert any(a and "Nariman" in a for a in authors)
    bachan = {c.opinion_by for c in judgments["SC-1980-bachan-singh"]}
    assert bachan == {"Sarkaria, J.", "Bhagwati, J."}  # majority and the dissent


def test_no_reporter_furniture_in_judgments(judgments):
    furniture = re.compile(
        r"\[(?:DR\.\s*)?[A-Z][A-Z. ]+,\s*(?:J|CJI)\.?\s*\]|SUPREME COURT REPORTS|^Agents? for\b",
        re.MULTILINE,
    )
    bad = [c.id for cs in judgments.values() for c in cs if furniture.search(c.text)]
    assert not bad, bad[:10]
    # the "... was delivered by" line itself is gone (the phrase can occur in quotes later)
    assert not [d for d, cs in judgments.items() if "was delivered by" in cs[0].text]
