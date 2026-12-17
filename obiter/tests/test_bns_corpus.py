"""Checks on the real BNS corpus. Skipped when the processed chunks aren't built
(run: python -m obiter.ingest.fetch && python -m obiter.ingest.build)."""

import re

import pytest

from obiter.config import CHUNKS_PATH

pytestmark = pytest.mark.skipif(not CHUNKS_PATH.exists(), reason="corpus not built")


@pytest.fixture(scope="module")
def chunks():
    from obiter.ingest.build import load_chunks

    return load_chunks()


def test_every_section_present_once_and_titled(chunks):
    sections = sorted({c.section for c in chunks if c.act == "BNS"})
    assert sections == list(range(1, 359))
    assert all(c.title for c in chunks)
    assert all(c.chapter_title for c in chunks)


def test_ids_unique_and_well_formed(chunks):
    ids = [c.id for c in chunks]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"BNS-s\d+(\(\d+\))?", i) for i in ids)


def test_known_sections(chunks):
    by_id = {c.id: c for c in chunks}
    assert by_id["BNS-s103"].title == "Punishment for murder"
    assert by_id["BNS-s318(1)"].title == "Cheating"
    assert by_id["BNS-s21"].text.startswith("21. Nothing is an offence which is done by a child")


def test_no_page_furniture_in_text(chunks):
    for c in chunks:
        assert not re.search(r"GAZETTE|IND\dIA|_{5}|UPLOADED|MINTO ROAD", c.text), c.id
        assert c.text.startswith(f"{c.section}.") or c.subsection, c.id
