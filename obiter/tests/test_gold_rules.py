from oath.schema import GoldItem

from obiter.eval.gold import _source, obiter_rules
from obiter.ingest.chunk import Chunk


def chunk(id_, title, act=None):
    return Chunk(id=id_, act=act or id_.split("-")[0], section="1", title=title, text="x" * 50)


CHUNKS = {c.id: c for c in [
    chunk("BNS-s318(1)-p1", "Cheating"),
    chunk("BNS-s85", "Husband or relative of husband of a woman subjecting her to cruelty"),
    chunk("IPC-s498A", "Husband or relative of husband of a woman subjecting her to cruelty"),
    chunk("SC-2015-shreya-singhal-pg1045-2", "Shreya Singhal v. Union of India", act="SC"),
]}


def item(cat, ids, q="A plain question?"):
    return GoldItem(id="q1", question=q, relevant_chunk_ids=ids, reference_answer="A. B.",
                    category=cat, split="test")


def messages(it):
    return [p.message for p in obiter_rules([it], CHUNKS)]


def test_source_of_chunk_ids():
    assert _source("BNS-s318(1)-p1") == "BNS"
    assert _source("SC-2015-shreya-singhal-pg1045-2") == "SC-2015-shreya-singhal"


def test_category_rules():
    assert messages(item("statute_lookup", ["BNS-s318(1)-p1"])) == []
    assert messages(item("unanswerable", [])) == []
    assert any("not one of" in m for m in messages(item("lookup", ["BNS-s85"])))
    assert any("no relevant_chunk_ids" in m for m in messages(item("unanswerable", ["BNS-s85"])))
    assert any("judgment chunk" in m for m in messages(item("case_holding", ["BNS-s85"])))
    assert any("IPC and the BNS" in m for m in messages(item("old_to_new", ["BNS-s85"])))
    assert messages(item("old_to_new", ["IPC-s498A", "BNS-s85"])) == []


def test_unknown_id_gets_suggestions():
    (msg,) = messages(item("statute_lookup", ["BNS-s318"]))
    assert "BNS-s318(1)-p1" in msg


def test_copied_title_warned():
    q = "What is the punishment for a husband or relative of husband subjecting a woman to cruelty?"
    assert any("repeats the title" in m for m in messages(item("statute_lookup", ["BNS-s85"], q)))
