"""Check an answer's citations against the passages it was given.

Answers cite passages by chunk ID in square brackets, after the claim they support:

    Cheating is punishable with up to seven years' imprisonment [BNS-s318(4)].
    The Court held that privacy is "intrinsic to the right to life" [SC-2017-puttaswamy-pg1000-2].

Several IDs may share one bracket: ``[IPC-s420; BNS-s318(4)]``. Words in double quotes are a
quotation and must appear in a passage cited in the same sentence (matched on letters and
digits only, since OCR'd judgments often lose spaces).

The checker is strict and needs no model. A citation fails if its ID is not in the corpus,
or is in the corpus but was not among the passages the answer was given (the writer could
not have read it), or if a quotation in its sentence is not found in any passage that
sentence cites. A sentence with no citation is reported as uncited, unless it is the
abstention sentence.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

ABSTAIN = "I can't answer this from the sources I have."

# A chunk ID: act code, dash, then letters, digits, dashes and parentheses (BNS-s2(28)).
_ID = r"[A-Z]{2,4}-[A-Za-z0-9()\-]+"
CITATION = re.compile(rf"\[\s*({_ID}(?:\s*[;,]\s*{_ID})*)\s*\]")
# Quote marks are paired in order, so in '"child" is defined as "any person ..."' the text
# between the second and third marks is not taken for a quotation.
QUOTE = re.compile(r"[\"“]([^\"“”]*)[\"”]")
MIN_QUOTE = 8  # shorter quoted bits are usually terms ("child"), not quotations
# Sentence ends: . ! ? followed by space and a capital, quote or bracket; or a line break.
# Abbreviations like "s." or "No." before a digit are not ends, since a digit follows.
_LEADING_CITATIONS = re.compile(rf"(?:\s*{CITATION.pattern}[\s.;,]*)+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(\[])|\n+")


@dataclass
class CitationIssue:
    sentence: int  # index into CheckResult.sentences
    chunk_id: str | None
    problem: str  # "unknown_id", "not_in_context", "quote_not_found", "uncited"
    detail: str = ""


@dataclass
class CheckResult:
    sentences: list[str]
    cited: list[str]  # distinct chunk IDs, in order of first citation
    issues: list[CitationIssue] = field(default_factory=list)
    abstained: bool = False

    @property
    def ok(self) -> bool:
        return not self.issues

    @property
    def valid_citations(self) -> list[str]:
        bad = {i.chunk_id for i in self.issues if i.problem in ("unknown_id", "not_in_context")}
        return [c for c in self.cited if c not in bad]

    def summary(self) -> str:
        if self.ok:
            return "abstained" if self.abstained else f"ok: {len(self.cited)} sources cited"
        return "; ".join(
            f"sentence {i.sentence + 1}: {i.problem}" + (f" {i.chunk_id}" if i.chunk_id else "")
            for i in self.issues
        )


def normalise(text: str) -> str:
    """For quote matching: same letters, ignoring case, spacing, quote styles and hyphenation."""
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "—": "-", "–": "-"}))
    text = re.sub(r"-\s*\n\s*", "", text)  # words hyphenated across a line break
    text = re.sub(r"\s+", " ", text)
    return text.lower().strip()


def letters(text: str) -> str:
    """Only letters and digits. Old judgments are OCR'd scans that often drop or add spaces
    ("behalfofthe"), so quotations are matched on letters and digits alone."""
    return re.sub(r"[\W_]+", "", normalise(text))


# Words that end in a full stop without ending a sentence: "Maneka Gandhi v. Union of India",
# "Art. 21", "Anr.", and initials such as "K. S. Puttaswamy".
_ABBREVIATIONS = {
    "v", "vs", "s", "ss", "sec", "art", "arts", "cl", "no", "nos", "para", "paras", "pg", "p",
    "j", "jj", "cj", "cji", "mr", "mrs", "ms", "dr", "anr", "ors", "ltd", "co", "corp", "govt",
    "e.g", "i.e", "etc", "viz", "cf", "ibid", "supra", "u/s", "st",
}


def split_sentences(answer: str) -> list[str]:
    text = answer.strip()
    sentences: list[str] = []
    start = 0
    for m in _SENTENCE_END.finditer(text):
        before = text[start:m.start()]
        last = before.rsplit(None, 1)[-1] if before.split() else ""
        word = last.rstrip(".").lstrip("(\"“").lower()
        if "\n" not in m.group() and (word in _ABBREVIATIONS or re.fullmatch(r"[a-z]", word)):
            continue
        sentences.append(before)
        start = m.end()
    sentences.append(text[start:])
    merged: list[str] = []
    for s in (s.strip() for s in sentences):
        if not s:
            continue
        # A citation written after the full stop ("... imprisonment. [BNS-s318(4)]") belongs
        # to the sentence before it.
        lead = _LEADING_CITATIONS.match(s)
        if merged and lead:
            merged[-1] = f"{merged[-1]} {lead.group().strip()}"
            s = s[lead.end():].strip()
            if not s:
                continue
        merged.append(s)
    return merged


def citations_in(sentence: str) -> list[str]:
    ids: list[str] = []
    for group in CITATION.findall(sentence):
        ids.extend(i.strip() for i in re.split(r"[;,]", group) if i.strip())
    return ids


def resolve(cid: str, passages: Mapping[str, str], corpus_ids: Collection[str] | None) -> str:
    """Map a citation of a sub-section to the passage that holds it.

    A short section is one passage ("BNS-s106", with its sub-sections (1) and (2) inside), and
    writers naturally cite "BNS-s106(2)". If that ID is not itself a passage but its parent
    was given to the writer, the citation is to the parent.
    """
    if cid in passages or (corpus_ids is not None and cid in corpus_ids):
        return cid
    parent = cid
    while (m := re.fullmatch(r"(.+)\([^()]*\)", parent)):
        parent = m.group(1)
        if parent in passages:
            return parent
    return cid


def check_answer(
    answer: str,
    passages: Mapping[str, str],
    corpus_ids: Collection[str] | None = None,
) -> CheckResult:
    """Check every citation and quotation in ``answer``.

    ``passages`` maps the chunk IDs the answer was given to their text. ``corpus_ids``, if
    given, tells an invented ID (unknown_id) apart from a real one the writer never saw
    (not_in_context); without it, both are reported as not_in_context.
    """
    sentences = split_sentences(answer)
    result = CheckResult(sentences=sentences, cited=[])
    if normalise(answer) == normalise(ABSTAIN):
        result.abstained = True
        return result

    norm_passages = {cid: letters(text) for cid, text in passages.items()}
    for n, sentence in enumerate(sentences):
        ids = citations_in(sentence)
        if not ids:
            if normalise(sentence) != normalise(ABSTAIN):
                result.issues.append(CitationIssue(n, None, "uncited", sentence[:80]))
            continue
        ids = [resolve(c, passages, corpus_ids) for c in ids]
        for cid in ids:
            if cid not in result.cited:
                result.cited.append(cid)
            if cid not in passages:
                known = corpus_ids is None or cid in corpus_ids
                result.issues.append(
                    CitationIssue(n, cid, "not_in_context" if known else "unknown_id")
                )
        sources = [norm_passages[c] for c in ids if c in norm_passages]
        for quote in QUOTE.findall(CITATION.sub("", sentence)):
            q = letters(quote)
            if len(quote.strip()) >= MIN_QUOTE and not any(q in s for s in sources):
                result.issues.append(
                    CitationIssue(n, ids[0] if len(ids) == 1 else None, "quote_not_found", quote[:80])
                )
    return result
