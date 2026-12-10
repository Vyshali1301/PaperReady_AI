# PaperReady AI — System Architecture

## 1. Architectural Style

PaperReady AI uses a **modular monolithic architecture**:

```text
Frontend → FastAPI API → Backend Services → Analysis Modules → Database & File Storage → Results & Reports
```

A modular monolith keeps deployment, local development, transactions, and testing straightforward while enforcing strict boundaries between analysis domains. Microservices are intentionally avoided so that shared document models, database transactions, and evaluation pipelines remain cohesive.

---

## 2. Frontend Architecture (`frontend/`)

- **Framework:** React + TypeScript + Vite
- **Styling:** Tailwind CSS
- **Folder Organization:**
  - `src/components/`: Reusable UI primitives (layout shells, status badges, cards).
  - `src/pages/`: Top-level route/view components (e.g., Dashboard / Overview).
  - `src/features/`: Feature-specific UI modules to be added in later phases (upload, report viewer, conference inspector).
  - `src/services/`: Typed HTTP client (`apiClient.ts`) and endpoint wrappers (`systemService.ts`) communicating with FastAPI.
  - `src/hooks/`: Reusable React hooks (e.g., backend health/status polling).
  - `src/types/`: Shared TypeScript interfaces mirroring backend Pydantic schemas.

The frontend never embeds credentials or performs document parsing directly; it communicates exclusively with the FastAPI backend over HTTP/JSON.

---

## 3. Backend Architecture (`backend/app/`)

- **`main.py`**: FastAPI application factory, lifespan hooks, CORS middleware, global exception handlers, `/health` endpoint, and `/api/v1` router mounting.
- **`core/`**:
  - `config.py`: Pydantic-based `Settings` loaded from environment variables / `.env`.
  - `logging.py`: Structured application logging configuration.
  - `exceptions.py`: Centralized error types and HTTP exception handlers.
- **`api/v1/`**: Versioned REST endpoints. Routes remain thin and delegate business logic to `services/`.
- **`services/`**: Application orchestration layer coordinating storage, database persistence, and analysis module execution.
- **`workers/`**: Reserved for background/async job execution (long-running document parsing, URL scraping, and multi-module pipelines).
- **`schemas/`**: Pydantic request and response models for strict validation and OpenAPI generation.

---

## 4. Database Architecture (`backend/app/database/`, `backend/app/models/`, `backend/migrations/`)

- **Engine:** PostgreSQL (no SQLite fallback) with connection pooling (`pool_size`, `max_overflow`, `pool_timeout`, `pool_pre_ping=True`).
- **ORM & Migrations:** SQLAlchemy 2.x + Alembic.
- `database/base.py`: Declarative `Base` for all ORM models.
- `database/session.py`: Lazy engine/sessionmaker setup, `close_database_engine()` on shutdown, `get_db()` dependency, and `check_database_connection()` diagnostic helper.
- `models/research_document.py`: `ResearchDocument` table (`research_documents`) storing UUID primary key, sanitized `original_filename`, unique `stored_filename`, unique SHA-256 `file_hash`, `processing_status`, `extraction_status`, `document_metadata`, `extracted_content`, and UTC timestamps.
- `models/document_analysis.py`: `DocumentAnalysis` table (`document_analyses`) storing Phase 3 module outputs (`structure_result`, `section_result`, `figures_tables_result`, `cross_reference_result`, `citations_result`, `references_result`, `writing_risk_result`), standardized `findings`, status (`PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`), and timestamps.
- `models/conference.py`: Six Phase 4 tables (`conferences`, `conference_editions`, `conference_sources`, `conference_extraction_runs`, `conference_requirements` with partial unique index `uq_conf_req_current_value`, and `conference_evidence`).
- `models/compliance.py`: Five Phase 5 tables (`compliance_assessments` with immutable `requirement_snapshots`, `compliance_findings`, `assessment_evidence`, `recommendations`, and `readiness_assessments`).
- `migrations/`: Alembic environment (`env.py`) configured to read `DATABASE_URL` from `app.core.config.settings` (with `%` escaping for URL-encoded passwords) and migrations `20261205_0001` through `20261209_0004`.

---

## 5. Analysis Module Organization (`backend/app/modules/`)

Each domain is isolated in its own package under `backend/app/modules/` so it can be developed, tested, and evaluated independently:

| Package | Responsibility |
|---|---|
| `document/` | Secure DOCX ingestion, XML/text/metadata extraction |
| `formatting/` | Page layout, margins, fonts, spacing, page limits, anonymization |
| `structure/` | Section detection, ordering, abstract/conclusion completeness |
| `figures_tables/` | Figure/table numbering, caption matching, cross-reference integrity |
| `citations/` | In-text citation extraction, reference list matching, style checks |
| `nlp/` | Shared tokenization, sentence segmentation, and text utilities |
| `ai_writing/` | Transparent linguistic risk indicators (no fabricated certainty) |
| `image_analysis/` | Embedded image DPI, resolution, and legibility checks |
| `conference/` | CFP / author-guidelines URL fetching and constraint extraction |
| `compliance/` | Cross-checking manuscript facts against conference constraints (`PASS`/`WARNING`/`ISSUE`/`UNKNOWN`) |
| `recommendations/` | Evidence-backed, prioritized improvement recommendations |

### Future Inter-Module Communication

In Phases 2–5, modules will **not** call each other's internal functions ad hoc:
1. Services invoke `document` to produce a canonical **Parsed Manuscript Representation** (stored in `storage/processed/` and indexed in PostgreSQL).
2. Independent manuscript modules (`formatting`, `structure`, `figures_tables`, `citations`, `ai_writing`, `image_analysis`, supported by `nlp`) read the canonical representation and emit typed **Module Finding** schemas.
3. `conference` independently produces a typed **Conference Requirement Profile**.
4. `compliance` and `recommendations` consume both profiles to generate the final **Publication Readiness Report**.

---

## 6. File Storage (`storage/`)

- `storage/originals/`: Raw uploaded DOCX files (never executed, stored with generated IDs).
- `storage/processed/`: Extracted intermediate JSON/images from manuscripts.
- `storage/reports/`: Exported readiness reports (JSON/PDF/HTML in later phases).

All generated files inside `storage/` are excluded from Git via `.gitignore`.
