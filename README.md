# PaperReady AI

**An Intelligent, Conference-Aware Research Paper Pre-Submission Analysis and Improvement System.**

PaperReady AI helps students, research scholars, and researchers evaluate **DOCX** and **PDF** research manuscripts against official conference requirements, inspect evidence-based findings in an interactive Manuscript Reviewer, and download genuinely annotated reviewed copies (`*_reviewed.docx` / `*_reviewed.pdf`).

> **Current Implementation Status:** **Phase 7 — Full Integration, Testing & Research Evaluation**
> Phases 1–6, Phase 6B (Stages A–H), and Phase 7 are implemented locally.

---

## 1. Eight-Module Scope & Honest Status

| # | Module | Package | Current Status | Notes |
|---|---|---|---|---|
| 1 | **Document & Formatting Analysis** | `app.modules.document`, `app.modules.formatting` | `implemented` (Partial spacing/page-count) | DOCX (including Strict OOXML normalization), text-based PDF extraction, page size, margins, columns, font family/size, paragraph spacing, and citation style; DOCX rendered page count and omitted line spacing remain `UNKNOWN` honestly. |
| 2 | **Figure & Table Cross-Reference Analysis** | `app.modules.figures_tables` | `implemented` | Caption extraction, numbering continuity, missing/ambiguous callouts, `References`-section exclusion, and multi-target DOCX/PDF annotation anchoring. |
| 3 | **Citation & Reference Verification** | `app.modules.citations` | `implemented` | Numeric & author-year citation mapping, unused/duplicate/incomplete ref detection, and 5-stage multi-source verification (Crossref, OpenAlex, Semantic Scholar, `doi.org`) with 6 statuses (`VERIFIED`, `PARTIALLY_VERIFIED`, `METADATA_MISMATCH`, `NOT_FOUND`, `CONFLICTING_RECORDS`, `VERIFICATION_UNAVAILABLE`). |
| 4 | **Paper Structure & Section Analysis** | `app.modules.structure` | `implemented` | Hierarchy-aware heading detection, core section presence/ordering, short/empty/repeated paragraph checks. |
| 5 | **AI-Writing Risk Analysis** | `app.modules.ai_writing` | `implemented` | Transparent stylistic risk indicators without claiming proof of AI authorship. |
| 6 | **Figure & Image Intelligence** | `app.modules.image_analysis` | `planned` (Unsupported) | Embedded PDF image counting & scanned-page detection exist; image DPI, resolution, and legibility analysis are not implemented. |
| 7 | **Conference Requirement Intelligence** | `app.modules.conference` | `implemented` | SSRF-hardened fetcher (pinned-IP HTTPS, DNS rebinding & redirect protection), deadline/timezone/formatting/submission extraction, slide-template exclusion, and `IEEE (Default Baseline)` fallback. |
| 8 | **Publication Readiness & Compliance Engine** | `app.modules.compliance`, `app.modules.recommendations` | `implemented` | Deterministic `phase5-v1` evaluator (`PASS`, `ISSUE`, `WARNING`, `UNKNOWN`, `NOT_APPLICABLE`), reconciled readiness breakdown (`primary` vs `advisory_warnings`), double-blind metadata/header/cue checks, snapshots, comparison, JSON reports. |

---

## 2. Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, React Router, `pdfjs-dist`, Vitest
- **Backend:** Python 3.12.10, FastAPI, Pydantic v2, `python-docx`, `lxml`, PyMuPDF (`pymupdf`), Pillow
- **Database:** PostgreSQL, SQLAlchemy 2.0, Alembic (`20261228_0011 (head)`)

For architecture, roadmap, reviewer pipeline, and evaluation details, see:
- [docs/architecture.md](docs/architecture.md)
- [docs/development_roadmap.md](docs/development_roadmap.md)
- [docs/reviewer_annotation_pipeline.md](docs/reviewer_annotation_pipeline.md)
- [docs/evaluation_methodology_and_results.md](docs/evaluation_methodology_and_results.md)

---

## 3. Setup & Running Locally

### Prerequisites
- **Python** 3.12 (64-bit)
- **Node.js** 20+ and **npm**
- **PostgreSQL** 15+ (database `paperready_ai`)

### Environment Variables
Copy `.env.example` to `.env` at the repository root and configure `DATABASE_URL`:
```bash
cp .env.example .env
```

### Backend Setup & Migrations
```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend Setup
```powershell
cd frontend
npm.cmd install
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

---

## 4. Running Tests & Evaluation

Run backend and frontend suites sequentially to avoid CPU contention:

```powershell
# Backend regression suite (from backend/)
.\.venv\Scripts\python.exe -m pytest -v

# Research evaluation & benchmarks (from backend/)
.\.venv\Scripts\python.exe -m evaluation.run_evaluation
.\.venv\Scripts\python.exe -m evaluation.run_benchmarks

# Frontend Vitest & production build (from frontend/)
npm.cmd test
npm.cmd run build
```

---

## 5. Known Limitations

- **No OCR:** Scanned or image-only PDF pages are detected and skipped (`SKIPPED_UNSUPPORTED`) rather than fabricated.
- **No Image Quality Inspection:** Module 6 (`image_analysis`) is a planned placeholder; DPI/resolution checks are not implemented.
- **Partial DOCX Layout Checks:** DOCX XML has no visual layout engine, so exact rendered `page_count` remains `UNKNOWN` (`page_count_verifiable: false`) and `line_spacing` remains `UNKNOWN` when omitted from styles/paragraphs.
- **External Reference Verification:** Live checks depend on Crossref, OpenAlex, Semantic Scholar, and `doi.org` availability and rate limits; `NOT_FOUND` indicates no automated match was found and is never proof of fabrication.
- **Double-Blind Anonymization Scope:** Checks DOCX core properties, headers/footers, XML revision/comment authors, and pre-abstract affiliation/email cues; cannot inspect author names embedded inside raster figures or full-body self-citations.
- **Single-User Local Deployment:** No user authentication or multi-tenant account isolation is implemented; ownership is scoped per `document_id`.
- **Desktop Office Viewers:** Reviewed DOCX/PDF files are verified programmatically via `python-docx`, `zipfile`, and `pymupdf`, and in Chromium via `pdfjs-dist`; desktop Microsoft Word / Adobe Acrobat rendering is not automated.
