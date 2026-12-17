"""Central settings: paths, data version and the list of sources."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
CHUNKS_PATH = PROCESSED_DIR / "chunks.jsonl"
MANIFEST_PATH = PROCESSED_DIR / "manifest.json"

DATA_VERSION = "v1-acts"

# Sections longer than this are split at sub-section boundaries.
MAX_CHUNK_CHARS = 2500

INDIACODE_API = "https://indiacode.gov.in/server/api"

# How a source is read:
#   gazette_pdf    Gazette of India layout: titles in the outer margin (BNS)
#   inline_pdf     India Code / Legislative Department layout: "12. Title.—Text" (IPC, COI)
#   indiacode_api  India Code's per-section records, fetched as JSON (ICA, ITA, CPA)
SourceKind = Literal["gazette_pdf", "inline_pdf", "indiacode_api"]


@dataclass(frozen=True)
class ActSource:
    code: str  # prefix used in chunk IDs, e.g. "BNS" -> "BNS-s318"
    title: str
    kind: SourceKind
    url: str  # PDF address, or the India Code record for API sources
    filename: str  # file in data/raw/
    unit: Literal["section", "article"] = "section"
    expected_sections: int | None = None  # gazette_pdf: sections are 1..N
    indiacode_act_id: str | None = None  # indiacode_api
    # inline_pdf layout
    min_font_size: float = 0.0  # smaller text is footnotes and footnote markers
    header_bottom: float = 0.0  # running page header sits above this
    toc_pages: tuple[int, int] | None = None  # 1-based, inclusive: arrangement of sections
    body_pages: tuple[int, int] | None = None  # 1-based, inclusive
    toc_start: str | None = None  # regex: TOC entries start after this line
    toc_end: str | None = None  # regex: and stop at this line
    body_end: str | None = None  # regex: body text stops at this line
    chapter_titles: dict[str, str] | None = None  # when the PDF's headings are unreadable

    @property
    def id_letter(self) -> str:
        return "a" if self.unit == "article" else "s"


# The IPC PDF's chapter headings are small caps stored as overlapping text layers, which
# extract as garble ("OF OFFENCCEHSA APGTAEINRS VT TI HE STATE"). Titles per the Code.
IPC_CHAPTERS = {
    "I": "Introduction",
    "II": "General Explanations",
    "III": "Of Punishments",
    "IV": "General Exceptions",
    "V": "Of Abetment",
    "VA": "Criminal Conspiracy",
    "VI": "Of Offences against the State",
    "VII": "Of Offences relating to the Army, Navy and Air Force",
    "VIII": "Of Offences against the Public Tranquillity",
    "IX": "Of Offences by or relating to Public Servants",
    "IXA": "Of Offences relating to Elections",
    "X": "Of Contempts of the Lawful Authority of Public Servants",
    "XI": "Of False Evidence and Offences against Public Justice",
    "XII": "Of Offences relating to Coin and Government Stamps",
    "XIII": "Of Offences relating to Weights and Measures",
    "XIV": "Of Offences affecting the Public Health, Safety, Convenience, Decency and Morals",
    "XV": "Of Offences relating to Religion",
    "XVI": "Of Offences affecting the Human Body",
    "XVII": "Of Offences against Property",
    "XVIII": "Of Offences relating to Documents and to Property Marks",
    "XIX": "Of the Criminal Breach of Contracts of Service",
    "XX": "Of Offences relating to Marriage",
    "XXA": "Of Cruelty by Husband or Relatives of Husband",
    "XXI": "Of Defamation",
    "XXII": "Of Criminal Intimidation, Insult and Annoyance",
    "XXIII": "Of Attempts to Commit Offences",
}

ACTS: dict[str, ActSource] = {
    "BNS": ActSource(
        code="BNS",
        title="The Bharatiya Nyaya Sanhita, 2023 (No. 45 of 2023)",
        kind="gazette_pdf",
        url="https://egazette.gov.in/WriteReadData/2023/250883.pdf",
        filename="bns_2023.pdf",
        expected_sections=358,
    ),
    "IPC": ActSource(
        code="IPC",
        title="The Indian Penal Code, 1860 (No. 45 of 1860), as amended (repealed by BNS from 1 July 2024)",
        kind="inline_pdf",
        url="https://www.iitk.ac.in/gc/pdf/IPC_186045.pdf",
        filename="ipc_1860.pdf",
        min_font_size=9.5,
        toc_pages=(1, 14),
        body_pages=(15, 112),
        chapter_titles=IPC_CHAPTERS,
    ),
    "COI": ActSource(
        code="COI",
        title="The Constitution of India, Part III (Fundamental Rights), as on 1 May 2024",
        kind="inline_pdf",
        url="https://cdnbbsr.s3waas.gov.in/s380537a945c7aaa788ccfcdf1b99b5d8f/uploads/2024/07/20240716890312078.pdf",
        filename="coi_2024.pdf",
        unit="article",
        min_font_size=8.5,
        header_bottom=210.0,
        toc_pages=(5, 6),
        toc_start=r"^PART III$",
        toc_end=r"^PART IV$",
        body_pages=(37, 52),
        body_end=r"^PART IV$",
    ),
    "ICA": ActSource(
        code="ICA",
        title="The Indian Contract Act, 1872 (No. 9 of 1872), as amended",
        kind="indiacode_api",
        url="https://indiacode.gov.in/",
        filename="ica_1872.json",
        indiacode_act_id="AC_CEN_3_20_00035_187209_1523268996428",
    ),
    "ITA": ActSource(
        code="ITA",
        title="The Information Technology Act, 2000 (No. 21 of 2000), as amended",
        kind="indiacode_api",
        url="https://indiacode.gov.in/",
        filename="ita_2000.json",
        indiacode_act_id="AC_CEN_45_76_00001_200021_1517807324077",
    ),
    "CPA": ActSource(
        code="CPA",
        title="The Consumer Protection Act, 2019 (No. 35 of 2019)",
        kind="indiacode_api",
        url="https://indiacode.gov.in/",
        filename="cpa_2019.json",
        indiacode_act_id="AC_CEN_21_44_00007_201935_1596441164903",
    ),
}
