"""Checks on the real corpus. Skipped when the processed chunks aren't built
(run: python -m obiter.ingest.fetch && python -m obiter.ingest.build)."""

import re
from collections import defaultdict

import pytest

from obiter.config import CHUNKS_PATH

pytestmark = pytest.mark.skipif(not CHUNKS_PATH.exists(), reason="corpus not built")

ID_PATTERN = re.compile(r"(BNS|IPC|ICA|ITA|CPA)-s\d+[A-Z]*(\(\d+\))?|COI-a\d+[A-Z]*(\(\d+\))?")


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
        out[c.act].add(c.section)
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
    assert by_id["BNS-s318(1)"].title == "Cheating"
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
    bad = [c.id for c in chunks if furniture.search(c.text)]
    assert not bad, bad[:10]
