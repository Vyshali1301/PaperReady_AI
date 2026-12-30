from dataclasses import dataclass, field
from typing import Any

UNSUPPORTED_FORMATTING_KEYS = {
    "template_or_style",
    "official_template_url",
    "figure_table_requirements",
    "author_affiliation_formatting",
}

NON_MANUSCRIPT_KEYS = {
    "submission_platform",
    "originality_requirement",
    "organizer_indexing_statement",
}

SUPPORTED_COMPLIANCE_KEYS = {
    "abstract_word_limit",
    "paper_word_limit",
    "accepted_file_formats",
    "review_anonymity_policy",
    "anonymization_instruction",
    "max_page_count",
    "min_page_count",
    "page_limit",
    "page_count_range",
    "paper_size",
    "font_family",
    "font_size",
    "column_layout",
    "line_spacing",
    "page_margins",
    "citation_style",
    "required_sections",
    "keywords_requirements",
}


@dataclass(frozen=True)
class NormalizedRequirement:
    """Structured internal representation of a Phase 4 ConferenceRequirement."""

    conference_requirement_id: str | None
    category: str
    requirement_key: str
    raw_text: str
    expected_value: dict[str, Any] | None
    comparison_operator: str | None
    unit: str | None
    conditions: str | None
    verification_status: str
    evaluable: bool
    unsupported_reason: str | None
    evidence_refs: list[dict[str, Any]] = field(default_factory=list)


def normalize_conference_requirement(req: Any) -> NormalizedRequirement:
    """Convert a Phase 4 ConferenceRequirement ORM/dict object into a NormalizedRequirement."""
    req_id = str(getattr(req, "id", None)) if getattr(req, "id", None) is not None else None
    category = getattr(req, "category")
    req_key = getattr(req, "requirement_key")
    raw_text = getattr(req, "raw_text")
    norm_val = getattr(req, "normalized_value", None)
    unit = getattr(req, "unit", None)
    conditions = getattr(req, "conditions", None)
    v_status = getattr(req, "verification_status")
    ev_items = getattr(req, "evidence_items", []) or []

    evidence_refs = [
        {
            "conference_evidence_id": str(ev.id) if getattr(ev, "id", None) else None,
            "source_url": getattr(ev, "source_url"),
            "source_page_title": getattr(ev, "source_page_title", None),
            "supporting_excerpt": getattr(ev, "supporting_excerpt"),
        }
        for ev in ev_items
    ]

    comparison_op: str | None = None
    evaluable = False
    unsupported_reason: str | None = None

    if category == "deadline":
        comparison_op = "timeline_check"
        if v_status in ("VERIFIED", "EXPIRED"):
            evaluable = True
        else:
            unsupported_reason = f"Deadline verification status is '{v_status}' and cannot be treated as a definite timeline rule."
    elif req_key == "abstract_word_limit":
        comparison_op = "<="
        if v_status == "VERIFIED" and isinstance(norm_val, dict) and isinstance(norm_val.get("max_words"), int):
            evaluable = True
        else:
            unsupported_reason = f"Abstract word limit is '{v_status}' or lacks a numeric max_words value."
    elif req_key == "accepted_file_formats":
        comparison_op = "in"
        if v_status == "VERIFIED" and isinstance(norm_val, dict) and norm_val.get("formats"):
            evaluable = True
        else:
            unsupported_reason = f"Accepted file formats requirement is '{v_status}' or lacks structured formats."
    elif req_key in ("review_anonymity_policy", "anonymization_instruction"):
        comparison_op = "metadata_check"
        if v_status == "VERIFIED":
            evaluable = True
        else:
            unsupported_reason = f"Anonymization requirement is '{v_status}'."
    elif req_key in (
        "paper_word_limit",
        "max_page_count",
        "min_page_count",
        "page_limit",
        "page_count_range",
        "paper_size",
        "font_family",
        "font_size",
        "column_layout",
        "line_spacing",
        "page_margins",
        "citation_style",
        "required_sections",
        "keywords_requirements",
    ):
        comparison_op = "formatting_match"
        if v_status == "VERIFIED" and isinstance(norm_val, dict):
            evaluable = True
        else:
            unsupported_reason = f"Formatting requirement '{req_key}' is '{v_status}' or lacks structured values."
    elif req_key in UNSUPPORTED_FORMATTING_KEYS:
        unsupported_reason = (
            f"Requirement '{req_key}' is reference/layout guidance that requires visual inspection or manual verification."
        )
    elif req_key in NON_MANUSCRIPT_KEYS:
        unsupported_reason = (
            f"Requirement '{req_key}' is an external submission/indexing condition not verifiable from static DOCX content."
        )
    else:
        unsupported_reason = f"No deterministic evaluator is registered for requirement key '{req_key}'."

    return NormalizedRequirement(
        conference_requirement_id=req_id,
        category=category,
        requirement_key=req_key,
        raw_text=raw_text,
        expected_value=norm_val,
        comparison_operator=comparison_op,
        unit=unit,
        conditions=conditions,
        verification_status=v_status,
        evaluable=evaluable,
        unsupported_reason=unsupported_reason,
        evidence_refs=evidence_refs,
    )
