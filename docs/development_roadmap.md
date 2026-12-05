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

## Phase 2: Backend, Database and Document Intelligence *(Current Phase)*

- Define `ResearchDocument` PostgreSQL ORM model and initial Alembic migration (`20261205_0001`).
- Implement secure DOCX upload validation (extension, MIME, size limit, empty rejection, ZIP-bomb/path-traversal checks, SHA-256 duplicate detection, safe UUID storage).
- Build `modules/document/` (`validator.py`, `extractor.py`) to extract metadata, paragraphs, headings, tables, ordered blocks, structural counts, warnings, and explicit limitations.
- Expose Document REST APIs (`POST /api/v1/documents/upload`, `GET /api/v1/documents`, `GET /api/v1/documents/{id}`, `GET /api/v1/documents/{id}/content`, `DELETE /api/v1/documents/{id}`).

## Phase 3: Research Paper Intelligence

- Implement manuscript-side analysis modules:
  - `modules/formatting/` (Document and Formatting Analysis)
  - `modules/figures_tables/` (Figure and Table Cross-reference Analysis)
  - `modules/citations/` (Citation and Reference Verification)
  - `modules/structure/` (Paper Structure Analysis)
  - `modules/ai_writing/` (AI-Writing Risk Analysis)
  - `modules/image_analysis/` (Figure and Image Intelligence)
  - `modules/nlp/` (Shared NLP utilities)
- Add unit and benchmark tests for each module with explicit `PASS` / `WARNING` / `ISSUE` / `UNKNOWN` states.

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
