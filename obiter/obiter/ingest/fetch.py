"""Download source documents into data/raw/.

Usage: python -m obiter.ingest.fetch BNS
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request

from obiter.config import ACTS, RAW_DIR, ActSource


def sha256_of(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(source: ActSource, force: bool = False):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    target = RAW_DIR / source.filename
    if target.exists() and not force:
        print(f"{source.code}: already present at {target}")
        return target
    req = urllib.request.Request(source.url, headers={"User-Agent": "Mozilla/5.0 (obiter-ingest)"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    if not data.startswith(b"%PDF"):
        raise RuntimeError(f"{source.url} did not return a PDF (got {data[:40]!r})")
    target.write_bytes(data)
    print(f"{source.code}: saved {len(data):,} bytes, sha256 {sha256_of(target)}")
    return target


if __name__ == "__main__":
    codes = sys.argv[1:] or list(ACTS)
    for code in codes:
        fetch(ACTS[code])
