from typing import Any

from app.modules.conference.standard_selector import select_formatting_standard


def build_conference_summary(
    *,
    conference: Any,
    edition: Any,
    sources: list[Any],
    latest_run: Any | None,
    requirements: list[Any],
) -> dict[str, Any]:
    """Build a structured conference summary separating verified, uncertain/conflicting, and unknown items."""
    verified_deadlines: list[dict[str, Any]] = []
    verified_formatting: list[dict[str, Any]] = []
    verified_submission: list[dict[str, Any]] = []
    uncertain_or_conflicting: list[dict[str, Any]] = []
    expired_items: list[dict[str, Any]] = []

    for req in requirements:
        item = {
            "id": str(req.id),
            "category": req.category,
            "requirement_key": req.requirement_key,
            "raw_text": req.raw_text,
            "normalized_value": req.normalized_value,
            "unit": req.unit,
            "conditions": req.conditions,
            "verification_status": req.verification_status,
            "evidence_count": len(req.evidence_items),
            "source_urls": sorted({ev.source_url for ev in req.evidence_items if getattr(ev, "source_url", None)}),
            "extraction_methods": sorted({ev.extraction_method for ev in req.evidence_items if getattr(ev, "extraction_method", None)}),
        }
        status = req.verification_status
        if status == "EXPIRED":
            expired_items.append(item)
        elif status in ("UNCERTAIN", "CONFLICTING", "UNKNOWN"):
            uncertain_or_conflicting.append(item)
        elif req.category == "deadline":
            verified_deadlines.append(item)
        elif req.category == "formatting":
            verified_formatting.append(item)
        else:
            verified_submission.append(item)

    standard_decision = select_formatting_standard(latest_run=latest_run, requirements=requirements)

    return {
        "conference": {
            "id": str(conference.id),
            "name": conference.name,
            "acronym": conference.acronym,
            "official_url": conference.official_url,
            "description": conference.description,
        },
        "edition": {
            "id": str(edition.id),
            "year": edition.year,
            "edition_label": edition.edition_label,
            "official_url": edition.official_url,
            "location": edition.location,
            "requirements_confirmed_at": (
                edition.requirements_confirmed_at.isoformat()
                if getattr(edition, "requirements_confirmed_at", None)
                else None
            ),
        },
        "formatting_standard": standard_decision.to_dict(),
        "latest_extraction": (
            {
                "run_id": str(latest_run.id),
                "run_number": latest_run.run_number,
                "status": latest_run.status,
                "reference_timestamp": latest_run.reference_timestamp.isoformat(),
                "timezone_assumptions": latest_run.timezone_assumptions,
                "completed_at": latest_run.completed_at.isoformat() if latest_run.completed_at else None,
                "limitations": latest_run.limitations or [],
            }
            if latest_run
            else None
        ),
        "important_dates": verified_deadlines,
        "formatting_rules": verified_formatting,
        "submission_instructions": verified_submission,
        "expired_items": expired_items,
        "uncertain_or_conflicting": uncertain_or_conflicting,
        "sources": [
            {
                "id": str(s.id),
                "url": s.url,
                "page_type": s.page_type,
                "page_title": s.page_title,
                "fetch_status": s.fetch_status,
                "last_fetched_at": s.last_fetched_at.isoformat() if s.last_fetched_at else None,
            }
            for s in sources
        ],
    }
