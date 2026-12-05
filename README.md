# PaperReady AI

**An Intelligent, Conference-Aware Research Paper Pre-Submission Analysis and Improvement System.**

PaperReady AI helps students, research scholars, and researchers evaluate their DOCX research manuscripts against official conference requirements before submission.

> **Current Implementation Status:** **Phase 1 — Project Foundation & Architecture**
> Only the foundational project skeleton, FastAPI backend shell, PostgreSQL/Alembic configuration, React + TypeScript + Vite + Tailwind frontend shell, and documentation are implemented. None of the eight analysis modules are implemented yet.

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

### 3) PostgreSQL Setup

Create a PostgreSQL database (for example `paperready_ai`) and ensure `DATABASE_URL` in `.env` matches your credentials:

```text
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/paperready_ai
```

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
