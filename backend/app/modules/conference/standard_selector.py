from dataclasses import dataclass
from typing import Any

IEEE_DEFAULT_NOTICE = (
    "No specific formatting standard or downloadable official manuscript template could be retrieved "
    "or verified from the conference website. PaperReady AI is using IEEE formatting as a default "
    "reference baseline only (not confirmed as conference-mandated)."
)
IEEE_PROVISIONAL_NOTICE = (
    "Conference formatting requirements could not be verified. "
    "IEEE formatting is being used provisionally as the default baseline."
)

IEEE_BASELINE_SPECS: dict[str, Any] = {
    "standard_code": "IEEE",
    "paper_size": "US Letter",
    "width_in": 8.5,
    "height_in": 11.0,
    "margins_in": {"top_in": 0.75, "bottom_in": 1.0, "left_in": 0.625, "right_in": 0.625},
    "column_layout": "double-column",
    "column_count": 2,
    "font_family": "Times New Roman",
    "body_font_size_pt": 10.0,
    "title_font_size_pt": 24.0,
    "line_spacing": 1.0,
    "citation_style": "numeric",
    "required_sections": ["abstract", "introduction", "references"],
    "keywords_label": "Index Terms / Keywords",
}


@dataclass(frozen=True)
class FormattingStandardDecision:
    """Deterministic selection of the active formatting baseline for a conference edition."""

    standard_code: str
    standard_label: str
    selection_mode: str  # CONFERENCE_TEMPLATE | CONFERENCE_EXPLICIT | IEEE_DEFAULT | IEEE_PROVISIONAL
    reason_message: str
    is_provisional: bool
    has_official_template: bool
    baseline_specs: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "standard_code": self.standard_code,
            "standard_label": self.standard_label,
            "selection_mode": self.selection_mode,
            "reason_message": self.reason_message,
            "is_provisional": self.is_provisional,
            "has_official_template": self.has_official_template,
            "baseline_specs": self.baseline_specs,
        }


def select_formatting_standard(
    *,
    latest_run: Any | None,
    requirements: list[Any],
) -> FormattingStandardDecision:
    """
    Apply mandatory conference-first formatting decision logic:
      Rule A: Conference specifies its own format or provides an inspected official template -> use it.
      Rule B: Conference guidelines verified, no specific format identified -> IEEE default.
      Rule C: Conference requirements could not be verified -> IEEE provisional baseline.
    """
    has_template_reqs = any(
        getattr(ev, "extraction_method", "") in ("official_template_inspector", "manual_template_upload")
        or getattr(req, "requirement_key", "") == "official_template_url"
        for req in requirements
        for ev in (getattr(req, "evidence_items", None) or [])
    )

    explicit_templates: list[str] = []
    formatting_reqs: list[Any] = []
    for req in requirements:
        if getattr(req, "category", None) == "formatting":
            formatting_reqs.append(req)
        if getattr(req, "requirement_key", None) == "template_or_style" and getattr(req, "verification_status", None) == "VERIFIED":
            norm = getattr(req, "normalized_value", None) or {}
            for tmpl in norm.get("templates") or []:
                if tmpl not in explicit_templates:
                    explicit_templates.append(str(tmpl))

    if has_template_reqs and not explicit_templates:
        return FormattingStandardDecision(
            standard_code="CONFERENCE_TEMPLATE",
            standard_label="Official Conference Template",
            selection_mode="CONFERENCE_TEMPLATE",
            reason_message="Official conference template specifications were extracted and are being used as the primary formatting reference.",
            is_provisional=False,
            has_official_template=True,
            baseline_specs={},
        )

    if explicit_templates:
        primary = explicit_templates[0]
        return FormattingStandardDecision(
            standard_code=primary.upper().replace(" ", "_"),
            standard_label=f"{primary} (Conference-Specified)",
            selection_mode="CONFERENCE_TEMPLATE" if has_template_reqs else "CONFERENCE_EXPLICIT",
            reason_message=(
                f"Conference guidelines explicitly specify {primary} formatting"
                + (" (with official template specifications)." if has_template_reqs else ".")
            ),
            is_provisional=False,
            has_official_template=has_template_reqs,
            baseline_specs=IEEE_BASELINE_SPECS if primary.upper() == "IEEE" else {},
        )

    run_status = getattr(latest_run, "status", None) if latest_run is not None else None
    verified_count = sum(
        1 for req in requirements if getattr(req, "verification_status", None) in ("VERIFIED", "EXPIRED")
    )

    # Rule C: Conference requirements could not be verified
    if latest_run is None or run_status == "FAILED" or verified_count == 0:
        return FormattingStandardDecision(
            standard_code="IEEE",
            standard_label="IEEE (Provisional Default)",
            selection_mode="IEEE_PROVISIONAL",
            reason_message=IEEE_PROVISIONAL_NOTICE,
            is_provisional=True,
            has_official_template=False,
            baseline_specs=IEEE_BASELINE_SPECS,
        )

    # Rule B: Conference guidelines verified, no specific format identified
    return FormattingStandardDecision(
        standard_code="IEEE",
        standard_label="IEEE (Default Baseline)",
        selection_mode="IEEE_DEFAULT",
        reason_message=IEEE_DEFAULT_NOTICE,
        is_provisional=False,
        has_official_template=False,
        baseline_specs=IEEE_BASELINE_SPECS,
    )
