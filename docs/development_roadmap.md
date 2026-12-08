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

## Phase 3: Research Paper Intelligence *(Current Phase)*

- Implement `DocumentAnalysis` PostgreSQL ORM model and Alembic migration (`20261207_0002`).
- Implement manuscript-side analysis modules:
  - `modules/structure/` (Paper Structure & Section Content Analysis)
  - `modules/figures_tables/` (Figure/Table Extraction & Cross-Reference Verification)
  - `modules/citations/` (In-Text Citation Extraction, Reference-List Verification, optional Crossref verification)
  - `modules/ai_writing/` (Explainable AI-Writing Risk Indicators — not proof of AI authorship)
  - `modules/nlp/` (Shared deterministic text utilities)
- Expose `/api/v1/documents/{document_id}/analyze` and sub-resource analysis endpoints with standardized `PASS` / `WARNING` / `ISSUE` / `UNKNOWN` findings.

## Phase 4: Conference Requirement Intelligence

- Implement `modules/conference/` to safely fetch and parse official conference websites, CFPs, and author-guidelines URLs.
- Extract verifiable constraints (page limits, template format, double-blind/anonymization rules, deadline/section rules) with source URL/quote provenance.
- Explicitly mark unverified or ambiguous rules as `UNKNOWN` rather than inventing requirements.

## Phase 5: Compliance and Recommendation Engine

- Implement `modules/compliance/` to compare manuscript findings against extracted conference requirements.
- Implement `modules/recommendations/` (Publication Readiness and Recommendation Engine) to produce evidence-based, prioritized, actionable guidance without arbitrary readiness percentages.
- Persist structured reports and support report export.

## Phase 6: Frontend Integration and Advanced Features

- Build interactive manuscript upload and conference URL submission workflows.
- Implement the Publication Readiness Report viewer with evidence drill-down (`PASS`, `WARNING`, `ISSUE`, `UNKNOWN`).
- Add submission history, comparison views, and asynchronous job status tracking.

## Phase 7: Full Integration, Testing and Research Evaluation

- End-to-end integration testing across frontend, FastAPI, workers, and PostgreSQL.
- Conduct reproducible academic evaluation in `research/evaluation/` against curated test manuscripts and conference CFPs.
- Security hardening, performance profiling, and final documentation review.
