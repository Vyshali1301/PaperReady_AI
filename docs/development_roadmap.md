# PaperReady AI — Seven-Phase Development Roadmap

This document defines the agreed seven-phase development plan for PaperReady AI. Each phase must be verified and approved before advancing.

---

## Phase 1: Project Foundation and Architecture *(Completed)*

- Establish the modular monolithic repository structure (`frontend/`, `backend/`, `storage/`, `research/`, `docs/`).
- Set up FastAPI with environment-based configuration, CORS, logging, error handling, `/health`, and `/api/v1`.
- Configure PostgreSQL + SQLAlchemy + Alembic migration scaffolding.
- Set up React + TypeScript + Vite + Tailwind CSS frontend shell with API service layer and honest status dashboard.
- Write initial architecture, roadmap, and setup documentation.
- Verify frontend build, backend startup, `/health`, and initial unit tests.

## Phase 2: Backend, Database and Document Intelligence *(Completed)*

- Define `ResearchDocument` PostgreSQL ORM model and initial Alembic migration (`20261205_0001`).
- Implement secure DOCX upload validation (extension, MIME, size limit, empty rejection, ZIP-bomb/path-traversal checks, SHA-256 duplicate detection, safe UUID storage).
- Build `modules/document/` (`validator.py`, `extractor.py`) to extract metadata, paragraphs, headings, tables, ordered blocks, structural counts, warnings, and explicit limitations.
- Expose Document REST APIs (`POST /api/v1/documents/upload`, `GET /api/v1/documents`, `GET /api/v1/documents/{id}`, `GET /api/v1/documents/{id}/content`, `DELETE /api/v1/documents/{id}`).

## Phase 3: Research Paper Intelligence *(Completed)*

- Implement `DocumentAnalysis` PostgreSQL ORM model and Alembic migration (`20261207_0002`).
- Implement manuscript-side analysis modules:
  - `modules/structure/` (Paper Structure & Section Content Analysis)
  - `modules/figures_tables/` (Figure/Table Extraction & Cross-Reference Verification)
  - `modules/citations/` (In-Text Citation Extraction, Reference-List Verification, optional Crossref verification)
  - `modules/ai_writing/` (Explainable AI-Writing Risk Indicators — not proof of AI authorship)
  - `modules/nlp/` (Shared deterministic text utilities)
- Expose `/api/v1/documents/{document_id}/analyze` and sub-resource analysis endpoints with standardized `PASS` / `WARNING` / `ISSUE` / `UNKNOWN` findings.

## Phase 4: Conference Requirement Intelligence *(Completed)*

- Implement `conferences`, `conference_editions`, `conference_sources`, `conference_extraction_runs`, `conference_requirements` (with `value_fingerprint` partial unique index), and `conference_evidence` tables (`20261208_0003`).
- Implement SSRF-hardened URL validation & pinned-IP `httpx` fetcher (`url_security.py`, `fetcher.py` with `trust_env=False`, TLS SNI/hostname checks, and per-hop redirect validation).
- Implement deterministic HTML parser, deadline/timezone/expiry extractor, formatting extractor, submission extractor, conflict detection, and safe refresh history.
- Expose `/api/v1/conferences` CRUD, extraction, requirements, sources, and summary endpoints.

## Phase 5: Compliance and Recommendation Engine *(Current Phase)*

- Implement `compliance_assessments`, `compliance_findings`, `assessment_evidence`, `recommendations`, and `readiness_assessments` tables (`20261209_0004`) with immutable requirement snapshots.
- Implement `modules/compliance/` (`normalizer.py`, `matcher.py`, `rules.py` `phase5-v1`, `engine.py`, `readiness.py`, `report_builder.py`) and `modules/recommendations/` (`engine.py`).
- Evaluate supported rules deterministically (`PASS`, `ISSUE`, `WARNING`, `UNKNOWN`, `NOT_APPLICABLE`) and compute categorical readiness (`NOT_READY`, `NEEDS_REVIEW`, `READY_WITH_LIMITATIONS`, `READY`).
- Expose `/api/v1/compliance/assessments` CRUD, comparison, findings, recommendations, readiness, evidence, and report endpoints.

## Phase 6: Frontend Integration and Advanced Features

- Build interactive manuscript upload and conference URL submission workflows.
- Implement the Publication Readiness Report viewer with evidence drill-down (`PASS`, `WARNING`, `ISSUE`, `UNKNOWN`).
- Add submission history, comparison views, and asynchronous job status tracking.

## Phase 7: Full Integration, Testing and Research Evaluation

- End-to-end integration testing across frontend, FastAPI, workers, and PostgreSQL.
- Conduct reproducible academic evaluation in `research/evaluation/` against curated test manuscripts and conference CFPs.
- Security hardening, performance profiling, and final documentation review.
