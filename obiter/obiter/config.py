"""Central settings: paths, data version and the list of sources."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
CHUNKS_PATH = PROCESSED_DIR / "chunks.jsonl"
MANIFEST_PATH = PROCESSED_DIR / "manifest.json"

DATA_VERSION = "v1-acts-judgments"

# API keys live in a .env file at the repository root (git-ignored; see .env.example).
ENV_PATH = PROJECT_ROOT.parent / ".env"


def load_env(path: Path = ENV_PATH) -> None:
    """Read KEY=value lines from .env into os.environ. A variable already set in the
    environment wins, so a key set in Windows or the shell overrides the file."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip().removeprefix("export ").strip(), value.strip().strip("\"'")
        if key and value and key not in os.environ:
            os.environ[key] = value

# Sections longer than this are split at sub-section boundaries, then at paragraphs.
MAX_CHUNK_CHARS = 2500
# Judgment chunks: paragraphs starting on one S.C.R. page, packed to at most this.
JUDGMENT_MAX_CHARS = 2000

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


# --- Supreme Court judgments ---------------------------------------------------------
# From the Indian Supreme Court Judgments open dataset (CC-BY-4.0, Dattam Labs, on the
# AWS Open Data registry), which holds the Supreme Court Reports (S.C.R.) as PDFs.
SC_BUCKET = "https://indian-supreme-court-judgments.s3.amazonaws.com"
SC_DATASET = "https://registry.opendata.aws/indian-supreme-court-judgments/"
JUDGMENT_DIR = "sc"  # under data/raw/


@dataclass(frozen=True)
class JudgmentSource:
    slug: str  # chunk IDs: "SC-<decided year>-<slug>-pg<S.C.R. page>-<n>"
    name: str
    decided: str  # ISO date
    citation: str  # S.C.R. citation
    neutral: str | None  # neutral citation ("2015 INSC 257"), when the dataset has one
    path: str  # dataset object name: "<year>_<vol>_<first page>_<last page>"
    bucket_year: int  # year folder in the dataset
    about: str  # why it is in the corpus
    # Opinions whose author's name OCR lost entirely ("J.-This writ petition ..."):
    # (S.C.R. page where the opinion starts, author)
    unnamed_authors: tuple[tuple[int, str], ...] = ()

    @property
    def doc_id(self) -> str:
        return f"SC-{self.decided[:4]}-{self.slug}"

    @property
    def url(self) -> str:
        return f"{SC_BUCKET}/data/pdf/year={self.bucket_year}/english/{self.path}_EN.pdf"

    @property
    def filename(self) -> str:
        return f"{JUDGMENT_DIR}/{self.path}.pdf"

    @property
    def first_page(self) -> int:
        return int(self.path.split("_")[-2])


def _j(slug, name, decided, citation, neutral, path, bucket_year, about, unnamed=()) -> JudgmentSource:
    return JudgmentSource(slug, name, decided, citation, neutral, path, bucket_year, about, unnamed)


# Landmark judgments on the six acts, picked by hand.
JUDGMENTS: list[JudgmentSource] = [
    # Constitution, Part III
    _j("puttaswamy", "Justice K.S. Puttaswamy (Retd.) v. Union of India", "2017-08-24",
       "[2017] 10 S.C.R. 569", "2017 INSC 801", "2017_10_569_999", 2017,
       "Privacy is a fundamental right under Articles 14, 19 and 21 (nine judges)"),
    _j("maneka-gandhi", "Maneka Gandhi v. Union of India", "1978-01-25",
       "[1978] 2 S.C.R. 621", "1978 INSC 16", "1978_2_621_776", 1978,
       "Procedure under Article 21 must be fair, just and reasonable; Articles 14, 19, 21 read together",
       ((643, "M.H. Beg, C.J."), (663, "P.N. Bhagwati, J."), (712, "V.R. Krishna Iyer, J."))),
    _j("olga-tellis", "Olga Tellis v. Bombay Municipal Corporation", "1985-07-10",
       "[1985] Supp. 2 S.C.R. 51", "1985 INSC 151", "S_1985_2_51_99", 1985,
       "Right to livelihood is part of the right to life under Article 21"),
    _j("indra-sawhney", "Indra Sawhney v. Union of India", "1992-11-16",
       "[1992] Supp. 2 S.C.R. 454", None, "S_1992_2_454_1007", 1992,
       "Reservations under Article 16(4): backward classes, creamy layer, 50% limit"),
    _j("vishaka", "Vishaka v. State of Rajasthan", "1997-08-13",
       "[1997] Supp. 3 S.C.R. 404", "1997 INSC 604", "S_1997_3_404_418", 1997,
       "Sexual harassment at the workplace violates Articles 14, 15, 19(1)(g) and 21; guidelines"),
    _j("dk-basu", "D.K. Basu v. State of West Bengal", "1996-12-18",
       "[1996] Supp. 10 S.C.R. 284", "1996 INSC 1508", "S_1996_10_284_320", 1996,
       "Safeguards on arrest and detention under Articles 21 and 22"),
    _j("hussainara-khatoon", "Hussainara Khatoon v. Home Secretary, State of Bihar", "1979-03-09",
       "[1979] 3 S.C.R. 532", "1979 INSC 66", "1979_3_532_544", 1979,
       "Speedy trial and free legal aid are part of Article 21", ((534, "P.N. Bhagwati, J."),)),
    _j("nandini-satpathy", "Nandini Satpathy v. P.L. Dani", "1978-04-07",
       "[1978] 3 S.C.R. 608", "1978 INSC 80", "1978_3_608_651", 1978,
       "Right against self-incrimination under Article 20(3) during police questioning"),
    _j("selvi", "Selvi v. State of Karnataka", "2010-05-05",
       "[2010] 5 S.C.R. 381", "2007 INSC 520", "2010_5_381_594", 2010,
       "Narco-analysis, polygraph and brain-mapping without consent violate Articles 20(3) and 21"),
    _j("shayara-bano", "Shayara Bano v. Union of India", "2017-08-22",
       "[2017] 9 S.C.R. 797", "2017 INSC 785", "2017_9_797_1158", 2017,
       "Instant triple talaq set aside; manifest arbitrariness under Article 14"),
    _j("common-cause", "Common Cause (A Regd. Society) v. Union of India", "2018-03-09",
       "[2018] 6 S.C.R. 1", "2018 INSC 223", "2018_6_1_386", 2018,
       "Right to die with dignity under Article 21; passive euthanasia and living wills"),
    _j("anuradha-bhasin", "Anuradha Bhasin v. Union of India", "2020-01-10",
       "[2020] 1 S.C.R. 812", "2020 INSC 31", "2020_1_812_908", 2020,
       "Internet shutdowns and Article 19: proportionality, orders must be published"),
    # IPC
    _j("navtej-johar", "Navtej Singh Johar v. Union of India", "2018-09-06",
       "[2018] 7 S.C.R. 379", "2018 INSC 790", "2018_7_379_746", 2018,
       "IPC s. 377 read down: consensual sex between adults decriminalised"),
    _j("joseph-shine", "Joseph Shine v. Union of India", "2018-09-27",
       "[2018] 11 S.C.R. 765", "2018 INSC 898", "2018_11_765_950", 2018,
       "IPC s. 497 (adultery) struck down under Articles 14, 15 and 21"),
    _j("independent-thought", "Independent Thought v. Union of India", "2017-10-11",
       "[2017] 13 S.C.R. 821", "2017 INSC 1030", "2017_13_821_920", 2017,
       "IPC s. 375 Exception 2 read down: sex with a wife under 18 is rape"),
    _j("bachan-singh", "Bachan Singh v. State of Punjab", "1980-05-09",
       "[1983] 1 S.C.R. 145", "1980 INSC 120", "1983_1_145_371", 1983,
       "Death penalty for murder (IPC s. 302) upheld; 'rarest of rare' cases"),
    _j("virsa-singh", "Virsa Singh v. State of Punjab", "1958-03-11",
       "[1958] 1 S.C.R. 1495", "1958 INSC 18", "1958_1_1495_1504", 1958,
       "IPC s. 300 'thirdly': injury sufficient in the ordinary course of nature to cause death",
       ((1497, "Vivian Bose, J."),)),
    _j("nanavati", "K.M. Nanavati v. State of Maharashtra", "1961-11-24",
       "[1962] Supp. 1 S.C.R. 567", "1961 INSC 322", "S_1962_1_567_681", 1962,
       "Grave and sudden provocation, IPC s. 300 Exception 1", ((572, "K. Subba Rao, J."),)),
    _j("kedar-nath", "Kedar Nath Singh v. State of Bihar", "1962-01-20",
       "[1962] Supp. 2 S.C.R. 769", "1962 INSC 17", "S_1962_2_769_812", 1962,
       "Sedition (IPC s. 124A) upheld only for incitement to violence or public disorder"),
    _j("arnesh-kumar", "Arnesh Kumar v. State of Bihar", "2014-07-02",
       "[2014] 8 S.C.R. 128", "2014 INSC 463", "2014_8_128_143", 2014,
       "No automatic arrest in IPC s. 498A cases; checklist before arrest"),
    _j("jacob-mathew", "Jacob Mathew v. State of Punjab", "2005-08-05",
       "[2005] Supp. 2 S.C.R. 307", "2005 INSC 334", "S_2005_2_307_341", 2005,
       "Medical negligence under IPC s. 304A must be gross"),
    # Contract Act
    _j("satyabrata-ghose", "Satyabrata Ghose v. Mugneeram Bangur & Co.", "1953-11-16",
       "[1954] 1 S.C.R. 310", "1953 INSC 71", "1954_1_310_329", 1954,
       "Frustration of contract under Contract Act s. 56"),
    _j("fateh-chand", "Fateh Chand v. Balkishan Dass", "1963-01-15",
       "[1964] 1 S.C.R. 515", "1963 INSC 1", "1964_1_515_534", 1964,
       "Penalty and liquidated damages under Contract Act s. 74: only reasonable compensation"),
    _j("brojo-nath", "Central Inland Water Transport Corporation Ltd. v. Brojo Nath Ganguly",
       "1986-04-06", "[1986] 2 S.C.R. 278", "1986 INSC 66", "1986_2_278_387", 1986,
       "Unconscionable contract terms are void under Contract Act s. 23 and Article 14"),
    _j("saw-pipes", "Oil & Natural Gas Corporation Ltd. v. Saw Pipes Ltd.", "2003-04-17",
       "[2003] 3 S.C.R. 691", "2003 INSC 241", "2003_3_691_741", 2003,
       "Liquidated damages under Contract Act ss. 73-74; arbitral award against public policy"),
    _j("kailash-nath", "Kailash Nath Associates v. Delhi Development Authority", "2015-01-09",
       "[2015] 1 S.C.R. 627", "2015 INSC 22", "2015_1_627_666", 2015,
       "Forfeiture of earnest money and proof of loss under Contract Act s. 74"),
    _j("energy-watchdog", "Energy Watchdog v. Central Electricity Regulatory Commission",
       "2017-04-11", "[2017] 3 S.C.R. 153", "2017 INSC 338", "2017_3_153_213", 2017,
       "Force majeure and frustration under Contract Act ss. 32 and 56"),
    # IT Act
    _j("shreya-singhal", "Shreya Singhal v. Union of India", "2015-03-24",
       "[2015] 5 S.C.R. 963", "2015 INSC 257", "2015_5_963_1074", 2015,
       "IT Act s. 66A struck down; ss. 69A and 79 upheld, s. 79(3)(b) read down"),
    # Consumer protection (decided under the 1986 Act; the 2019 Act keeps the concepts)
    _j("vp-shantha", "Indian Medical Association v. V.P. Shantha", "1995-11-13",
       "[1995] Supp. 5 S.C.R. 110", "1995 INSC 720", "S_1995_5_110_151", 1995,
       "Medical services are a 'service' under consumer protection law"),
    _j("mk-gupta", "Lucknow Development Authority v. M.K. Gupta", "1993-11-05",
       "[1993] Supp. 3 S.C.R. 615", "1993 INSC 365", "S_1993_3_615_637", 1993,
       "Housing construction by a public authority is a 'service'; compensation for harassment"),
    _j("emaar-mgf", "Emaar MGF Land Ltd. v. Aftab Singh", "2018-12-10",
       "[2018] 14 S.C.R. 791", "2018 INSC 1184", "2018_14_791_827", 2018,
       "Consumer complaints can proceed despite an arbitration clause"),
    _j("pioneer-urban", "Pioneer Urban Land & Infrastructure Ltd. v. Govindan Raghavan",
       "2019-04-02", "[2019] 5 S.C.R. 1169", "2019 INSC 458", "2019_5_1169_1184", 2019,
       "One-sided builder agreements are an unfair trade practice; refund with interest"),
]
