from obiter.answer.cite import ABSTAIN, check_answer, citations_in, split_sentences
from obiter.answer.pipeline import answer, build_prompt
from obiter.ingest.chunk import Chunk

PASSAGES = {
    "BNS-s318(4)": "(4) Whoever cheats and thereby dishonestly induces the person deceived to deliver "
                   "any property shall be punished with imprisonment for a term which may extend to "
                   "seven years, and shall also be liable to fine.",
    "SC-2017-puttaswamy-pg1000-2": "The right to privacy is protected as an intrinsic part of the "
                                   "right to life and personal liberty under Article21.",
}
CORPUS = set(PASSAGES) | {"IPC-s420"}


def test_split_keeps_case_names_and_initials_together():
    s = split_sentences("In Maneka Gandhi v. Union of India the Court read Art. 21 widely [X-a]. "
                        "K. S. Puttaswamy followed it [Y-b].")
    assert len(s) == 2


def test_citation_after_full_stop_joins_its_sentence():
    s = split_sentences("Cheating is punishable. [BNS-s318(4)] Fine is also possible [BNS-s318(4)].")
    assert s == ["Cheating is punishable. [BNS-s318(4)]", "Fine is also possible [BNS-s318(4)]."]


def test_several_ids_in_one_bracket():
    assert citations_in("Both apply [IPC-s420; BNS-s318(4)].") == ["IPC-s420", "BNS-s318(4)"]


def test_good_answer_passes():
    r = check_answer('Cheating that induces delivery of property carries up to "imprisonment for a '
                     'term which may extend to seven years" [BNS-s318(4)]. Privacy is part of the '
                     "right to life [SC-2017-puttaswamy-pg1000-2].", PASSAGES, CORPUS)
    assert r.ok, r.summary()
    assert r.cited == ["BNS-s318(4)", "SC-2017-puttaswamy-pg1000-2"]


def test_quote_matches_despite_ocr_spacing():
    r = check_answer('Privacy is "personal liberty under Article 21" [SC-2017-puttaswamy-pg1000-2].',
                     PASSAGES, CORPUS)
    assert r.ok, r.summary()


def test_failures_are_named():
    r = check_answer("Cheating is punishable [BNS-s999]. See also [IPC-s420]. It is serious. "
                     'The term is "up to ten years in prison" [BNS-s318(4)].', PASSAGES, CORPUS)
    problems = [(i.problem, i.chunk_id) for i in r.issues]
    assert ("unknown_id", "BNS-s999") in problems
    assert ("not_in_context", "IPC-s420") in problems
    assert ("uncited", None) in problems
    assert ("quote_not_found", "BNS-s318(4)") in problems
    assert r.valid_citations == ["BNS-s318(4)"]


def test_abstention():
    r = check_answer(ABSTAIN, PASSAGES, CORPUS)
    assert r.ok and r.abstained and not r.cited


def _chunk(cid, text):
    return Chunk(id=cid, act=cid.split("-")[0], section="1", title="T", text=text)


def test_pipeline_shows_only_checked_answers():
    chunks = {cid: _chunk(cid, t) for cid, t in PASSAGES.items()}
    retriever = lambda q, k: ["BNS-s318(4)"]  # noqa: E731
    prompts = []

    def good(prompt):
        prompts.append(prompt)
        return "Up to seven years [BNS-s318(4)]."

    a = answer("What is the punishment?", retriever, chunks, good)
    assert a.shown_draft and a.text == "Up to seven years [BNS-s318(4)]."
    assert "[BNS-s318(4)]" in prompts[0] and "SC-2017" not in prompts[0]

    bad = answer("What is the punishment?", retriever, chunks,
                 lambda p: "Up to seven years [SC-2017-puttaswamy-pg1000-2].")
    assert bad.text == ABSTAIN and bad.check.issues[0].problem == "not_in_context"


def test_prompt_lists_passages_with_ids():
    p = build_prompt("Q?", [_chunk("BNS-s318(4)", "text")])
    assert "[BNS-s318(4)]" in p and p.rstrip().endswith("Answer:")
