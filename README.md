# PaperReady AI

**An Intelligent, Conference-Aware Research Paper Pre-Submission Analysis and Improvement System.**

PaperReady AI helps students, research scholars, and researchers evaluate their DOCX research manuscripts against official conference requirements before submission.

> **Current Implementation Status:** **Phase 5 — Compliance and Recommendation Engine**
> Phases 1–5 are implemented: foundation, PostgreSQL models & Alembic migrations (`20261205_0001` through `20261209_0004`), secure DOCX upload/extraction, manuscript-side intelligence modules, SSRF-hardened Conference Requirement Intelligence, and the deterministic Compliance & Publication Readiness Engine (`phase5-v1`). Phases 6–7 (Full Frontend Integration and Research Evaluation) are not yet implemented.

---

## 1. Problem Statement

Researchers frequently face desk rejections or avoidable reviewer criticisms due to formatting mismatches, missing sections, broken figure/table cross-references, incomplete citations, low-resolution figures, or overlooked Call for Papers (CFP) constraints (such as page limits, anonymization rules, or mandatory ethics statements). Manually cross-checking a manuscript against evolving conference guidelines is tedious and error-prone.

## 2. Project Objectives

- Accept a research manuscript in **DOCX** format and an official **conference website, CFP, or author-guidelines URL**.
- Analyze the manuscript and conference requirements independently using specialized, deterministic and AI-assisted modules.
- Compare extracted manuscript properties against verified conference constraints, clearly distinguishing `PASS`, `WARNING`, `ISSUE`, and `UNKNOWN`.
- Generate an evidence-based publication-readiness report with actionable recommendations.

## 3. Eight-Module Scope

The complete system encompasses eight mandatory modules (to be implemented in subsequent phases):

1. **Document and Formatting Analysis** — Margins, fonts, spacing, page count, template and anonymization checks.
2. **Figure and Table Cross-reference Analysis** — Numbering continuity, in-text callouts, orphan/missing captions.
3. **Citation and Reference Verification** — Citation-reference mapping, formatting consistency, completeness checks.
4. **Paper Structure Analysis** — Presence and logical ordering of standard academic sections (Abstract, Introduction, Methodology, Results, Conclusion, etc.).
5. **AI-Writing Risk Analysis** — Transparent linguistic risk indicators without fabricated certainty claims.
6. **Figure and Image Intelligence** — Resolution, DPI, legibility, and figure-caption alignment.
7. **Conference Requirement Intelligence** — Fetching and structuring constraints from official CFP / author-guidelines URLs.
8. **Publication Readiness and Recommendation Engine** — Evidence-based compliance aggregation and prioritized improvement guidance.

## 4. Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React, TypeScript, Vite, Tailwind CSS |
| **Backend** | Python, FastAPI, Pydantic |
| **Database** | PostgreSQL, SQLAlchemy, Alembic |
| **Testing** | Pytest, Vitest, React Testing Library |
| **Version Control** | Git (GitHub-compatible monorepo structure) |

## 5. Architecture Overview

PaperReady AI follows a **modular monolithic architecture**:

```text
Frontend (React + TS)
   │ HTTP / JSON (/api/v1)
   ▼
FastAPI API Layer (backend/app/api)
   │
   ▼
Backend Services (backend/app/services)
   │
   ▼
Independent Analysis Modules (backend/app/modules/*)
   │
   ├──► PostgreSQL via SQLAlchemy & Alembic (backend/app/database)
   └──► Local File Storage (storage/originals, processed, reports)
```

For detailed design notes, see [docs/architecture.md](docs/architecture.md) and [docs/development_roadmap.md](docs/development_roadmap.md).

## 6. Prerequisites

- **Python** 3.11+ (tested on Python 3.15)
- **Node.js** 20+ and **npm**
- **PostgreSQL** 15+ (for database persistence)
- **Git**

## 7. Setup Instructions

### 1) Environment Variables

Copy `.env.example` to `.env` at the repository root and update values (especially `DATABASE_URL`):

```bash
cp .env.example .env
```

### 2) Backend Setup

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3) PostgreSQL Setup & Migrations

Create a PostgreSQL database (`paperready_ai`) and ensure `DATABASE_URL` in `.env` matches your credentials:

```text
DATABASE_URL=postgresql+psycopg://<user>:<password>@localhost:5432/paperready_ai
```

Apply Alembic migrations from `backend/`:

```bash
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

## 8. Document API Usage (Illustrative Examples)

> **Note:** The JSON payloads below are **illustrative examples** showing the expected schema, not live output from a specific run.

- `POST /api/v1/documents/upload` — Upload a `.docx` file (`multipart/form-data` field `file`)
- `GET /api/v1/documents?skip=0&limit=20` — List uploaded documents (metadata/status only)
- `GET /api/v1/documents/{document_id}` — Get document metadata and processing status
- `GET /api/v1/documents/{document_id}/content` — Get extracted paragraphs, headings, tables, structural counts, warnings, and limitations
- `DELETE /api/v1/documents/{document_id}` — Delete document record and stored file

### Phase 3 Analysis Endpoints
- `POST /api/v1/documents/{document_id}/analyze` — Run Phase 3 analysis (Structure, Sections, Figures/Tables, Cross-References, Citations/References, Writing-Risk Indicators)
- `GET /api/v1/documents/{document_id}/analysis` — Retrieve latest complete analysis & standardized findings
- `GET /api/v1/documents/{document_id}/analysis/status` — Retrieve analysis status & timestamps
- `GET /api/v1/documents/{document_id}/analysis/sections` — Retrieve structure & section-level analysis
- `GET /api/v1/documents/{document_id}/analysis/figures-tables` — Retrieve figure & table extraction results
- `GET /api/v1/documents/{document_id}/analysis/cross-references` — Retrieve cross-reference verification findings
- `GET /api/v1/documents/{document_id}/analysis/citations` — Retrieve citation & reference-list verification
- `GET /api/v1/documents/{document_id}/analysis/writing-risk` — Retrieve explainable AI-writing risk indicators (*not proof of AI authorship*)

### Phase 4 Conference Requirement Intelligence Endpoints
- `POST /api/v1/conferences`, `GET /api/v1/conferences`, `GET/PATCH/DELETE /api/v1/conferences/{conference_id}`
- `POST /api/v1/conferences/{conference_id}/editions`, `GET /api/v1/conferences/{conference_id}/editions/{edition_id}`
- `POST /api/v1/conferences/{conference_id}/editions/{edition_id}/extract` — Safely fetch official pages & extract evidence-backed requirements
- `GET /api/v1/conferences/{conference_id}/editions/{edition_id}/extractions` — Extraction run history & refresh diffs
- `GET /api/v1/conferences/{conference_id}/editions/{edition_id}/requirements` (supports `?category=`, `?status=`, `?include_history=`) & `/{requirement_id}`
- `GET /api/v1/conferences/{conference_id}/editions/{edition_id}/sources` & `/summary`

### Phase 5 Compliance & Readiness Endpoints
- `POST /api/v1/compliance/assessments` — Run deterministic compliance, recommendation, and readiness evaluation (`phase5-v1`)
- `GET /api/v1/compliance/assessments` — List assessments (`skip`, `limit`, `?document_id=`, `?edition_id=`)
- `GET /api/v1/compliance/assessments/compare?baseline_id=...&target_id=...` — Compare two historical assessment snapshots
- `GET /api/v1/compliance/assessments/{assessment_id}` — Retrieve full assessment details
- `GET /api/v1/compliance/assessments/{assessment_id}/findings` (`?status=`, `?category=`), `/recommendations` (`?priority=`), `/readiness`, `/evidence`, `/report`

Illustrative `POST /api/v1/documents/upload` response (`201 Created`):

```json
{
  "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "original_filename": "example_paper.docx",
  "file_extension": ".docx",
  "file_size": 42150,
  "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "file_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "upload_timestamp": "2026-12-05T12:00:00Z",
  "processing_status": "EXTRACTED",
  "extraction_status": "COMPLETED",
  "document_metadata": {
    "original_filename": "example_paper.docx",
    "file_size": 42150,
    "title": "Sample Paper Title",
    "author": "A. Researcher"
  },
  "error_message": null
}
```

### Known Phase 2 Limitations
- DOCX XML extraction does not perform visual rendering; exact page counts, margins, and line wrapping are not verified in Phase 2.
- Complex embedded objects (equations, vector drawings, content controls) may not be fully represented as plain text.

### 4) Frontend Setup

```bash
cd frontend
npm install
```

## 8. Running the Application

### Run Backend

```bash
cd backend
.\.venv\Scripts\uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health check: `GET http://127.0.0.1:8000/health`
- API v1 system status: `GET http://127.0.0.1:8000/api/v1/system/status`
- OpenAPI docs: `http://127.0.0.1:8000/docs`

### Run Frontend

```bash
cd frontend
npm run dev
```

- Local UI: `http://localhost:5173`

## 9. Running Tests

### Backend (Pytest)

```bash
cd backend
.\.venv\Scripts\pytest
```

### Frontend (Vitest + React Testing Library)

```bash
cd frontend
npm test
```
