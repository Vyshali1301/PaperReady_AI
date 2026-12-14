# PaperReady AI — Reviewer Annotation & Artifact Pipeline (Phase 6B, Stages A–F)

## 1. Overview
The Reviewer Annotation Pipeline connects persisted Phase 3 manuscript intelligence (`DocumentAnalysis`) and Phase 5 conference compliance assessments (`ComplianceAssessment`) to exact manuscript locations (`DocumentLocationAnchor`), generating separate reviewed DOCX (`w:highlight` + `word/comments.xml`) and PDF (`pymupdf` Highlight + popup comments) artifacts under `backend/storage/processed/`.

Original uploaded manuscripts under `backend/storage/originals/` are never modified.

---

## 2. Eight-Module Annotation Matrix

| # | Module | Source Layer | Annotatable Findings | Report-Only / Skipped Findings |
|---|--------|--------------|----------------------|--------------------------------|
| 1 | **Document & Formatting Analysis** (`formatting`) | Phase 5 Compliance (`category="formatting"`) | None by default unless a specific span exists | `abstract_word_limit` (`SECTION_ONLY`), `file_format`, `page_limit`, `font_size`, `margin`, `line_spacing`, and unsupported formatting rules (`UNANCHORED`) |
| 2 | **Figure & Table Cross-Reference Analysis** (`figures_tables`, `cross_references`) | Phase 3 | `xref-missing-targets`, `xref-ambiguous-references`, `xref-unknown-targets`, `fig-duplicate-numbering`, `tbl-duplicate-numbering`, `fig-missing-captions`, `tbl-missing-captions` (when exact callout/caption excerpt matches) | `xref-all-matched` (`PASS` summary), `fig-unsupported-objects` (`SKIPPED_UNSUPPORTED` / `UNANCHORED`) |
| 3 | **Citation & Reference Verification** (`citations`) | Phase 3 | `cite-unmatched-in-text`, `ref-unused-entries`, `ref-incomplete-entries`, `ref-duplicate-entries` (with extracted `(para N)` hints) | `cite-all-matched` (`PASS` summary), `ref-section-missing`, `ref-section-empty`; external Crossref verification remains unverified unless explicitly enabled and reachable |
| 4 | **Paper Structure & Section Analysis** (`structure`, `section_content`) | Phase 3 | `struct-duplicate-*`, `struct-order-*`, `sec-empty-sections`, `sec-short-sections`, `sec-repeated-paragraphs`, `sec-hierarchy-jumps`, `sec-misplaced-after-references` | `struct-no-headings`, `struct-missing-core-sections`, `struct-core-sections-present` |
| 5 | **AI-Writing Risk Analysis** (`ai_writing`) | Phase 3 | `ai-writing-risk-indicators` when evidence is an actual manuscript phrase/sentence excerpt (labeled as stylistic risk indicator, never proof of AI authorship) | `ai-writing-no-indicators` (`PASS`), diagnostic metric strings (`analyzed_sentences=...`, `Mean length=...`) |
| 6 | **Figure & Image Analysis** (`image_analysis`) | Phase 3 (`image_analysis` / `figures_tables`) | None until image-level inspection is implemented | All `image_analysis` and `fig-unsupported-objects` findings remain report-only (`UNANCHORED` / `SKIPPED_UNSUPPORTED`) |
| 7 | **Conference Requirement & Deadline Analysis** (`conference`, `deadline`, `submission`, `metadata`) | Phase 4 & Phase 5 | None (conference-level rules are not manuscript spans) | All `deadline`, `submission`, `metadata`, `CONFLICTING`, `UNCERTAIN`, and `UNKNOWN` rules remain report-only |
| 8 | **Publication Readiness & Recommendation Engine** (`readiness`, `compliance`, `intrinsic_manuscript_quality`) | Phase 5 | `intrinsic_manuscript_quality` findings only when backed by an actual manuscript excerpt (deduplicated against Phase 3 findings when both are included) | Global readiness statuses (`READY`, `NEEDS_MINOR_REVISION`, `NEEDS_MAJOR_REVISION`, `INSUFFICIENT_DATA`) and `PASS`/`NOT_APPLICABLE`/`UNKNOWN` summary rules |

---

## 3. Supported Location Types
- **DOCX:** Paragraph index (`paragraph_index`), single-paragraph table cell (`table_index`, `table_row_index`, `table_col_index`), and character offsets (`char_start`, `char_end`) with multi-run splitting that preserves existing `w:rPr` formatting.
- **PDF:** Page number (`page_number`), block index (`block_index`), bounding box (`bbox`), and exact/multi-line text matching inside the block `clip_rect` via PyMuPDF (`page.search_for(..., quads=True)`).
- **Eligibility Thresholds:**
  - `EXACT`: eligible.
  - `FUZZY`: eligible only when `matching_confidence >= 0.78` and unambiguous.
  - `SECTION_ONLY`, `UNANCHORED`, low-confidence `FUZZY`, repeated ambiguous occurrences, overlapping spans, and scanned/image-only PDF pages are preserved as skipped/report-only with explicit `annotation_status` and `reason`.

---

## 4. API & Artifact Lifecycle
- **Artifact States:** `PENDING` -> `GENERATING` -> `COMPLETED` or `FAILED`.
- **Endpoints (`/api/v1/documents/{document_id}`):**
  - `POST /annotations/generate` (format-agnostic, supports `force_regenerate`)
  - `POST /annotations/docx` / `POST /annotations/pdf`
  - `GET /artifacts` (version history)
  - `GET /artifacts/{artifact_id}` & `GET /artifacts/{artifact_id}/summary`
  - `GET /artifacts/{artifact_id}/annotations`, `/annotations/by-module`, `/annotations/skipped`
  - `GET /artifacts/{artifact_id}/download`

---

## 5. Known Limitations & Future Work
- OCR for scanned/image-only PDF pages is not implemented (`SKIPPED_UNSUPPORTED`).
- Multi-paragraph DOCX table cells where a span crosses `\n` are skipped (`SKIPPED_UNSUPPORTED`).
- Image resolution/DPI analysis (Module 6) and global formatting/layout inspection (Module 1) remain placeholder/report-only.
- Frontend Reviewer UI (Stage G) and full E2E testing (Stage H) are separate subsequent stages.
