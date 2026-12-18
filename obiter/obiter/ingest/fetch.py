"""Download sources into data/raw/.

PDF sources are saved as-is. India Code sources are saved as one JSON file holding every
section record of the act (official text as HTML, title, number, footnotes).

Supreme Court judgments are downloaded from the open dataset into data/raw/sc/.

Usage: python -m obiter.ingest.fetch            # all acts and judgments
       python -m obiter.ingest.fetch ICA ITA    # some acts
       python -m obiter.ingest.fetch SC         # judgments only
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from obiter.config import ACTS, INDIACODE_API, JUDGMENTS, RAW_DIR, ActSource, JudgmentSource

USER_AGENT = "Mozilla/5.0 (obiter-ingest; research project)"


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _get(url: str, accept: str = "*/*") -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def fetch_pdf(source: ActSource, target: Path) -> None:
    data = _get(source.url)
    if not data.startswith(b"%PDF"):
        raise RuntimeError(f"{source.url} did not return a PDF (got {data[:40]!r})")
    target.write_bytes(data)


def _meta(item: dict, key: str) -> str | None:
    values = item.get("metadata", {}).get(key) or []
    return values[0]["value"] if values else None


def fetch_indiacode_sections(act_id: str, page_size: int = 100) -> list[dict]:
    """All SECTION records of one central act, via India Code's DSpace search API."""
    query = f'dc.identifier.act_id:"{act_id}" AND dc.identifier.collection:SECTION'
    records, page = [], 0
    while True:
        url = (
            f"{INDIACODE_API}/discover/search/objects?query={urllib.parse.quote(query)}"
            f"&dsoType=ITEM&size={page_size}&page={page}"
        )
        result = json.loads(_get(url, accept="application/json"))["_embedded"]["searchResult"]
        for obj in result["_embedded"]["objects"]:
            item = obj["_embedded"]["indexableObject"]
            records.append(
                {
                    "section_number": _meta(item, "dc.identifier.section_number"),
                    "order": _meta(item, "dc.identifier.order_number"),
                    "title": _meta(item, "dc.title"),
                    "html": _meta(item, "dc.identifier.section_page_note"),
                    "footnote_html": _meta(item, "dc.identifier.section_footnote"),
                    "act_name": _meta(item, "dc.identifier.act_name"),
                    "handle": item.get("handle"),
                    "uuid": item.get("uuid"),
                }
            )
        page += 1
        if page >= result["page"]["totalPages"]:
            break
        time.sleep(0.5)  # be polite to a public government server
    return records


def fetch(source: ActSource, force: bool = False) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    target = RAW_DIR / source.filename
    if target.exists() and not force:
        print(f"{source.code}: already present at {target.name}")
        return target
    if source.kind == "indiacode_api":
        records = fetch_indiacode_sections(source.indiacode_act_id)
        target.write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{source.code}: saved {len(records)} section records")
    else:
        fetch_pdf(source, target)
        print(f"{source.code}: saved {target.stat().st_size:,} bytes, sha256 {sha256_of(target)}")
    return target


def fetch_judgment(src: JudgmentSource, force: bool = False) -> Path:
    target = RAW_DIR / src.filename
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not force:
        return target
    data = _get(src.url)
    if not data.startswith(b"%PDF"):
        raise RuntimeError(f"{src.url} did not return a PDF (got {data[:40]!r})")
    target.write_bytes(data)
    print(f"{src.doc_id}: saved {len(data):,} bytes")
    time.sleep(0.5)
    return target


if __name__ == "__main__":
    args = sys.argv[1:]
    force = "--force" in args
    codes = [a for a in args if a != "--force"] or [*ACTS, "SC"]
    for code in codes:
        if code == "SC":
            for src in JUDGMENTS:
                fetch_judgment(src, force=force)
            print(f"SC: {len(JUDGMENTS)} judgments present")
        else:
            fetch(ACTS[code], force=force)
