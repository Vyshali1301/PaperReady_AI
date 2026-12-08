import re
from datetime import datetime
from typing import Any

from app.modules.conference.html_parser import ParsedConferencePage

_BLIND_RE = re.compile(r"\b(double[\s-]+blind|single[\s-]+blind|open\s+review)\b", re.I)
_PLATFORM_RE = re.compile(r"\b(OpenReview|EasyChair|Microsoft\s+CMT|CMT|HotCRP|EDAS)\b", re.I)
_INDEXING_RE = re.compile(
    r"\b(Scopus|Web\s+of\s+Science|IEEE\s+Xplore|ACM\s+Digital\s+Library|SpringerLink|DBLP)\b",
    re.I,
)


def extract_submission_requirements_from_page(
    page: ParsedConferencePage,
    *,
    retrieved_at: datetime,
) -> list[dict[str, Any]]:
    """Extract blind-review policy, submission platform, tracks, and indexing claims."""
    candidates: list[dict[str, Any]] = []

    for block in page.text_blocks:
        lowered = block.lower()

        def _add(
            category: str,
            key: str,
            norm: dict[str, Any] | None,
            status: str = "VERIFIED",
            notes: str | None = None,
        ) -> None:
            candidates.append(
                {
                    "category": category,
                    "requirement_key": key,
                    "raw_text": block[:500],
                    "normalized_value": norm,
                    "unit": None,
                    "conditions": None,
                    "verification_status": status,
                    "source_url": page.url,
                    "source_page_title": page.page_title,
                    "retrieved_at": retrieved_at,
                    "supporting_excerpt": block[:500],
                    "extraction_method": "deterministic_submission_rule",
                    "notes": notes,
                }
            )

        blind_m = _BLIND_RE.search(block)
        if blind_m:
            policy = blind_m.group(1).lower().replace(" ", "-")
            _add("submission", "review_anonymity_policy", {"policy": policy})

        if "anonymiz" in lowered or "omit author" in lowered or "remove author" in lowered:
            _add("submission", "anonymization_instruction", {"anonymization_mentioned": True})

        plat_m = _PLATFORM_RE.search(block)
        if plat_m and any(k in lowered for k in ("submit", "submission", "portal", "via", "through", "system")):
            _add("submission", "submission_platform", {"platform": plat_m.group(1)})

        if any(k in lowered for k in ("original", "unpublished", "not under review", "simultaneous submission")):
            _add("eligibility", "originality_requirement", {"originality_required": True})

        idx_m = _INDEXING_RE.search(block)
        if idx_m and any(k in lowered for k in ("index", "publish", "proceeding")):
            _add(
                "indexing_claim",
                "organizer_indexing_statement",
                {"database": idx_m.group(1), "independently_verified": False},
                status="VERIFIED",
                notes="Organizer-claimed indexing statement on official page; not independently verified against external indexing database.",
            )

    return candidates
