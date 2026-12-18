from oath.gold import check_gold, count_sentences, summarize
from oath.schema import GoldItem


def item(id_, q="What is the punishment for cheating?", ids=("A-1",), cat="lookup", split="dev",
         ans="Cheating is punished under section 318. The term may extend to seven years."):
    return GoldItem(id=id_, question=q, relevant_chunk_ids=list(ids), reference_answer=ans,
                    category=cat, split=split)


def test_clean_set_has_no_problems():
    assert check_gold([item("q1"), item("q2", q="Another question?")], known_ids={"A-1"}) == []


def test_duplicates_unknown_ids_and_empty_fields():
    items = [item("q1"), item("q1", q="Different?"), item("q2"), item("q3", q="x?", ids=["B-9"]),
             item("q4", q="y?", ans="")]
    msgs = {(p.item_id, p.message.split(" ")[0]) for p in check_gold(items, known_ids={"A-1"})}
    assert ("q1", "id") in msgs  # id used twice
    assert ("q2", "same") in msgs  # same question as q1
    assert ("q3", "unknown") in msgs
    assert ("q4", "empty") in msgs


def test_sentence_count_ignores_abbreviations():
    text = ("Yes. In Justice K.S. Puttaswamy (Retd.) v. Union of India (2017), the bench held "
            "that privacy is protected by Article 21. It overruled M.P. Sharma.")
    assert count_sentences(text) == 3
    assert count_sentences("See s. 318 of the BNS. Done.") == 2


def test_summary():
    s = summarize([item("q1"), item("q2", q="z?", ids=[], cat="unanswerable", split="test")])
    assert s["total"] == 2 and s["by_split"] == {"dev": 1, "test": 1}
    assert s["unanswerable_share"] == 0.5
