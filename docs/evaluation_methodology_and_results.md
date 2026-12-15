# PaperReady AI — Research Evaluation Methodology & Measured Results (Phase 7)

## 1. Evaluation Scope & Honesty Policy

All metrics below are **measured** from the deterministic offline evaluation harness ([run_evaluation.py](file:///c:/Users/vysha/Desktop/Projects/ConfCheckAI/backend/evaluation/run_evaluation.py)) and benchmark script ([run_benchmarks.py](file:///c:/Users/vysha/Desktop/Projects/ConfCheckAI/backend/evaluation/run_benchmarks.py)) executed in `backend/.venv` (Python 3.12.10).

- No metrics are extrapolated or fabricated.
- Capabilities without ground-truth corpora or implementation are explicitly reported as `NOT_EVALUATED`, `PARTIAL`, or `UNSUPPORTED`.

---

## 2. Evaluation Datasets

1. **Controlled Manuscript Corpus (`6` synthetic ground-truth cases: `3` DOCX, `3` PDF):**
   - `docx_clean_standard`: Standard 6-section DOCX with valid figure & citation.
   - `docx_broken_xref_and_citations`: Missing `Figure 7` target, unmatched `[99]`, uncited `[2]`, missing Conclusion.
   - `docx_ambiguous_missing_table`: Repeated text (`Repeated phrase alpha`) + missing `Table 3`.
   - `pdf_clean_standard`: Standard single-page PDF with valid sections and `[1]` citation.
   - `pdf_issues_and_scanned_page`: 2-page mixed PDF (Page 1 text with `Figure 9` and `[77]`; Page 2 scanned/image-only).
   - `pdf_rotated_letter_multipage`: 3-page PDF mixing Letter size (`612x792`) and `90°` rotated page (`Figure 12`).
2. **Conference CFP HTML Corpus (`2` controlled HTML fixtures):**
   - `html_clear`: Explicit UTC deadline, 200-word abstract limit, 8-page PDF limit, double-blind anonymity.
   - `html_ambiguous`: Empty `<div id="root">` SPA marker + ambiguous `IST` timezone.

---

## 3. Measured Module & Annotation Metrics

### A. Module Detection Metrics (Controlled Corpus)

| Module | TP | FP | FN | Precision | Recall | F1 | Status / Notes |
|---|---:|---:|---:|---:|---:|---:|---|
| **Structure (`struct-*`)** | 6 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | Verified on 6 cases |
| **Cross-References (`xref-*`)** | 3 | 2 | 2 | 0.6000 | 0.6000 | 0.6000 | Heuristic treats `"Figure 1 summarizes..."` at paragraph start as a caption; `pdf_issues_and_scanned_page` reports `xref-unknown-targets` when uncaptioned image exists |
| **Citations & References (`cite-*`, `ref-*`)** | 6 | 7 | 0 | 0.4615 | 1.0000 | 0.6315 | `FP` count reflects `ref-incomplete-entries` firing on short synthetic references lacking DOI/venue |
| **AI-Writing Risk (`ai_writing`)** | — | — | — | — | — | — | `NOT_EVALUATED` (stylistic risk indicators; no binary AI-authorship ground truth) |
| **Figure & Image Intelligence (`image_analysis`)** | — | — | — | — | — | — | `UNSUPPORTED` (Module 6 image DPI/resolution inspection not implemented) |
| **Document & Formatting (`formatting`)** | — | — | — | — | — | — | `PARTIAL` (only `abstract_word_limit` and `file_format` evaluated in Phase 5; margins/fonts/spacing unsupported) |

### B. Anchoring, Placement & Safety Metrics

- **Exact/Fuzzy Anchor Match Accuracy:** `1.0000` (`6 / 6` expected annotatable findings matched).
- **Annotation Placement Accuracy:** `0.8571` (`6 / 7` expected findings applied cleanly into reviewed DOCX/PDF artifacts).
- **Report-Only Preservation Rate:** `1.0000` (global/summary findings never forced into arbitrary text highlights).
- **Scanned Page Protection:** `true` (Page 2 of `pdf_issues_and_scanned_page` flagged as scanned and never falsely highlighted).

### C. Conference Extractor Checks (`5 / 6` passed)

- `clear_deadline_extracted`: `true`
- `ambiguous_ist_marked_uncertain`: `true`
- `spa_flagged_when_root_empty`: `true`
- `abstract_word_limit_extracted`: `true`
- `anonymity_extracted`: `true`
- `page_limit_extracted`: `false` (under `"Papers may be up to 8 pages in PDF format."`, `extract_formatting_from_page` requires phrasing matched by its `page_limit` pattern).

---

## 4. Measured Performance & Concurrency Benchmarks

Executed via `.\.venv\Scripts\python.exe -m evaluation.run_benchmarks`:

- **20-Section DOCX (`37,194` bytes):**
  - Extraction: `3.254 s` | Analysis: `0.1379 s` | DOCX Annotation: `0.1638 s` | Applied Annotations: `3`
- **20-Page PDF (`11,749` bytes):**
  - Extraction: `0.1261 s` | Analysis: `0.1002 s` | PDF Annotation: `1.1007 s` | Applied Annotations: `3`
- **Peak Traced Python Memory (`tracemalloc`):** `3.36 MB`
- **Concurrent Requests (`16` parallel `GET /health` + `/api/v1/system/status` across `8` worker threads):**
  - `all_200`: `true` (`16 / 16` HTTP `200 OK`) | Total elapsed: `1.9198 s`
