"""In-text citation extraction and reference-list verification module (Phase 3)."""

from app.modules.citations.analyzer import analyze_citations_and_references
from app.modules.citations.crossref_client import verify_doi_with_crossref

__all__ = ["analyze_citations_and_references", "verify_doi_with_crossref"]
