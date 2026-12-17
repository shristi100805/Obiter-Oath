# Data sources

Raw files live in `data/raw/` and processed chunks in `data/processed/`. Both are
git-ignored; rebuild them with the commands in the README.

| Code | Document | Source URL | Downloaded | SHA-256 | Terms |
|------|----------|------------|------------|---------|-------|
| BNS | The Bharatiya Nyaya Sanhita, 2023 (No. 45 of 2023), Gazette of India Extraordinary, Part II Section 1, No. 53, 25 Dec 2023 (CG-DL-E-25122023-250883) | https://egazette.gov.in/WriteReadData/2023/250883.pdf | 2026-12-18 | `67c92f7869420685e6cdc29b1bdde19fff91312b10241b3ed3e1163c5399600b` | Official Government of India gazette publication. Acts of Parliament are public documents; only links and hashes are stored in this repo. |

Notes
- India Code (indiacode.nic.in) serves its files through a JavaScript viewer, so the
  official e-Gazette PDF is used instead. Same enacted text.
