"""Conference Requirement Intelligence module (Phase 4)."""

from app.modules.conference.deadline_extractor import extract_deadlines_from_page
from app.modules.conference.evidence_manager import (
    compute_changes_summary,
    compute_value_fingerprint,
    consolidate_and_detect_conflicts,
)
from app.modules.conference.fetcher import FetchedPage, fetch_conference_page
from app.modules.conference.formatting_extractor import extract_formatting_from_page
from app.modules.conference.html_parser import ParsedConferencePage, parse_conference_html
from app.modules.conference.submission_extractor import extract_submission_requirements_from_page
from app.modules.conference.summary_builder import build_conference_summary
from app.modules.conference.url_security import ValidatedUrlTarget, validate_public_http_url

__all__ = [
    "FetchedPage",
    "ParsedConferencePage",
    "ValidatedUrlTarget",
    "build_conference_summary",
    "compute_changes_summary",
    "compute_value_fingerprint",
    "consolidate_and_detect_conflicts",
    "extract_deadlines_from_page",
    "extract_formatting_from_page",
    "extract_submission_requirements_from_page",
    "fetch_conference_page",
    "parse_conference_html",
    "validate_public_http_url",
]
