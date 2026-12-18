# Data sources (corpus v1)

Raw files live in `data/raw/` and processed chunks in `data/processed/`. Both are
git-ignored; rebuild them with `python -m obiter.ingest.fetch` and
`python -m obiter.ingest.build`. `data/processed/manifest.json` records the hash of
each raw file a build used. All files were downloaded on 2026-12-18.

| Code | Document | Source | Format | SHA-256 of raw file |
|------|----------|--------|--------|---------------------|
| BNS | The Bharatiya Nyaya Sanhita, 2023 (No. 45 of 2023), as enacted. Gazette of India Extraordinary, Part II Section 1, No. 53, 25 Dec 2023 (CG-DL-E-25122023-250883) | e-Gazette of India: https://egazette.gov.in/WriteReadData/2023/250883.pdf | PDF, Gazette layout | `67c92f7869420685e6cdc29b1bdde19fff91312b10241b3ed3e1163c5399600b` |
| IPC | The Indian Penal Code, 1860 (No. 45 of 1860), consolidated with amendments. Repealed by the BNS from 1 July 2024; kept for older judgments and IPC-to-BNS mapping | India Code-format text hosted by IIT Kanpur: https://www.iitk.ac.in/gc/pdf/IPC_186045.pdf | PDF, India Code layout | `03565d4e0a4cfa4c7af8f0887c41b4b165634e5871b6cd73ff5addcb60fb3db1` |
| COI | The Constitution of India, Part III (Fundamental Rights, articles 12–35), as on 1 May 2024 | Legislative Department, Ministry of Law and Justice (legislative.gov.in, files on S3WaaS): https://cdnbbsr.s3waas.gov.in/s380537a945c7aaa788ccfcdf1b99b5d8f/uploads/2024/07/20240716890312078.pdf | PDF, pages 37–52 | `819ba7adc5e5ae4063f26c82472283ba682ddb662e5a7f864cf26984d99b26ed` |
| ICA | The Indian Contract Act, 1872 (No. 9 of 1872), as amended | India Code section records, act ID `AC_CEN_3_20_00035_187209_1523268996428`, via https://indiacode.gov.in/server/api | JSON | `9a5f51fb26d2ddf253cc457574a670f4184abbccaaafb8e4c026cafbbde9e65d` |
| ITA | The Information Technology Act, 2000 (No. 21 of 2000), as amended (incl. 2008 amendments) | India Code section records, act ID `AC_CEN_45_76_00001_200021_1517807324077` | JSON | `386043492e6458591f560ac5f54572471becd30f48ae29acb11798af2a27901c` |
| CPA | The Consumer Protection Act, 2019 (No. 35 of 2019) | India Code section records, act ID `AC_CEN_21_44_00007_201935_1596441164903` | JSON | `296e143cbc6f699258beebcacfa63bf70cbb8eabc388c9b0a22a0b087d89d43c` |

## Terms

All six are Acts of Parliament or the Constitution, published by the Government of India.
Only links, IDs and hashes are stored in this repo; the texts themselves are downloaded by
`fetch.py`.

## Notes on source choice

- **India Code** moved to indiacode.gov.in. Its old file links (indiacode.nic.in/bitstream/...)
  return the web app instead of the file. Its REST API serves every section of a central act
  as a separate record with the official, amended text, title and footnotes, so ICA, ITA and
  CPA are taken from there.
- **IPC** has no section records on India Code since its repeal, and the Legislative
  Department's old PDF links are gone. The IIT Kanpur copy is the India Code consolidated
  text with amendments (it contains ss. 304B, 376D and 498A). Its headings are small caps
  stored as overlapping text layers, so IPC chapter titles come from a fixed table in
  `obiter/config.py` rather than from the PDF.
- **IT Act**: the original 2000 Gazette text (e.g. on cca.gov.in) lacks the 2008 amendments
  (ss. 43A, 66A–66F and others), so it is not used.
- **Repealed sections** are left out of the chunks and listed in the manifest: Contract Act
  ss. 76–123 (now Sale of Goods Act 1930) and 239–266 (now Partnership Act 1932); IPC stubs
  such as s. 13; Constitution arts. 31, 31D and 32A.
- **IT Act s. 66A** is kept, with its official note that the Supreme Court struck it down in
  *Shreya Singhal v. Union of India* (2015), because users ask about it.

## Supreme Court judgments

32 landmark judgments on the six acts, listed with their S.C.R. citations and the reason
each is included in `JUDGMENTS` in `obiter/config.py`. The PDFs are the official Supreme
Court Reports volumes, taken from the
[Indian Supreme Court Judgments](https://registry.opendata.aws/indian-supreme-court-judgments/)
open dataset (Dattam Labs, AWS Open Data; licence **CC-BY-4.0**, so attribution is required
wherever this corpus is used). Files are fetched from
`https://indian-supreme-court-judgments.s3.amazonaws.com/data/pdf/year=<YYYY>/english/<path>_EN.pdf`;
each file's SHA-256 is recorded in `data/processed/manifest.json` at build time.

- Only the court's text is used. The S.C.R. headnote at the start of each report is the
  editors' summary, not the judgment, so it is left out, as are the counsel lists, page
  headers, margin line letters (A–H), footnotes and the reporter's closing lines.
- Older volumes are scanned and OCR'd, so the text contains OCR errors
  (e.g. "Section 66Aofthe"). Quotes from judgments must be checked tolerantly.
- Chunk IDs are anchored to S.C.R. pages (`SC-2015-shreya-singhal-pg1023-1`), the
  standard Indian pin cite. The court's own paragraph numbers are kept as metadata where
  printed; they are not IDs, because older judgments have none and multi-judge judgments
  restart them for each opinion.
- Consumer-law judgments were decided under the Consumer Protection Act, 1986; the 2019
  Act in the corpus keeps the same concepts (consumer, service, unfair trade practice).
- Selvi v. State of Karnataka: the report's first page prints "May 5, 2007" and the
  dataset copies it, but the judgment was delivered on 5 May 2010. It is reported in the
  2010 volume, and J.M. Panchal J., on the bench, joined the Supreme Court in 2008.
