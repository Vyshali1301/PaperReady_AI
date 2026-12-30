from typing import Any

from app.modules.conference.standard_selector import FormattingStandardDecision


def _font_matches(actual: str | None, expected: str | None) -> bool:
    if not actual or not expected:
        return False
    a = actual.lower().replace("-", " ").strip()
    e = expected.lower().replace("-", " ").strip()
    if e in a or a in e:
        return True
    # Common PDF subset/Times aliases
    if "times" in e and any(alias in a for alias in ("times", "nimbusrom", "tinos", "timesnewroman")):
        return True
    return False


def evaluate_formatting_against_standard(
    paper_props: dict[str, Any],
    standard_decision: FormattingStandardDecision,
    *,
    rule_version: str = "phase5-v1",
) -> list[dict[str, Any]]:
    """
    Evaluate document-level formatting properties against the active formatting standard
    (Conference Explicit/Template, IEEE Default, or IEEE Provisional).

    Only emits PASS/ISSUE when the parser can reliably inspect the property; otherwise emits UNKNOWN.
    """
    profile: dict[str, Any] = paper_props.get("formatting_profile") or {}
    if not profile:
        return []
    specs: dict[str, Any] = standard_decision.baseline_specs or {}
    is_ieee_baseline = standard_decision.standard_code == "IEEE"
    is_advisory_baseline = standard_decision.selection_mode in ("IEEE_DEFAULT", "IEEE_PROVISIONAL")
    deviation_status = "WARNING" if is_advisory_baseline else "ISSUE"
    source_label = standard_decision.standard_label
    findings: list[dict[str, Any]] = []

    def _make_finding(
        *,
        rule_id: str,
        requirement_key: str,
        status: str,
        severity: str,
        explanation: str,
        actual_value: dict[str, Any] | None = None,
        expected_value: dict[str, Any] | None = None,
        limitation: str | None = None,
        source_excerpt: str | None = None,
    ) -> dict[str, Any]:
        return {
            "conference_requirement_id": None,
            "rule_id": rule_id,
            "rule_version": rule_version,
            "category": "formatting_baseline",
            "requirement_key": requirement_key,
            "status": status,
            "severity": severity,
            "explanation": explanation,
            "actual_value": actual_value,
            "expected_value": expected_value,
            "comparison_details": {
                "formatting_standard": standard_decision.standard_code,
                "selection_mode": standard_decision.selection_mode,
                "is_provisional": standard_decision.is_provisional,
            },
            "limitation": limitation,
            "evidence_items": [
                {
                    "conference_evidence_id": None,
                    "document_analysis_id": paper_props.get("document_analysis_id"),
                    "evidence_type": "formatting_baseline",
                    "source_reference": f"formatting_standard:{source_label}",
                    "excerpt": source_excerpt or standard_decision.reason_message,
                }
            ],
        }

    # 1. Page size
    actual_ps = profile.get("page_size")
    expected_ps = specs.get("paper_size")
    if expected_ps:
        if not actual_ps:
            findings.append(
                _make_finding(
                    rule_id="FMT_PAGE_SIZE",
                    requirement_key="paper_size",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Page size could not be determined from the uploaded manuscript.",
                    expected_value={"paper_size": expected_ps},
                    limitation="Document section page dimensions were unavailable.",
                )
            )
        elif actual_ps.lower() == expected_ps.lower():
            findings.append(
                _make_finding(
                    rule_id="FMT_PAGE_SIZE",
                    requirement_key="paper_size",
                    status="PASS",
                    severity="info",
                    explanation=f"Page size '{actual_ps}' matches {source_label} baseline ({expected_ps}).",
                    actual_value={"paper_size": actual_ps, "width_in": profile.get("width_in"), "height_in": profile.get("height_in")},
                    expected_value={"paper_size": expected_ps},
                )
            )
        else:
            findings.append(
                _make_finding(
                    rule_id="FMT_PAGE_SIZE",
                    requirement_key="paper_size",
                    status=deviation_status,
                    severity="medium",
                    explanation=f"Page size is '{actual_ps}' ({profile.get('width_in')}x{profile.get('height_in')} in), whereas {source_label} expects '{expected_ps}'.",
                    actual_value={"paper_size": actual_ps, "width_in": profile.get("width_in"), "height_in": profile.get("height_in")},
                    expected_value={"paper_size": expected_ps},
                )
            )

    # 2. Page margins (DOCX verifiable; PDF marked UNKNOWN honestly)
    expected_margins = specs.get("margins_in")
    if expected_margins:
        if not profile.get("margins_verifiable"):
            findings.append(
                _make_finding(
                    rule_id="FMT_PAGE_MARGINS",
                    requirement_key="page_margins",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Page margins cannot be reliably verified from this file format.",
                    expected_value=expected_margins,
                    limitation="PDF margin measurement without layout/header separation is not reliably supported.",
                )
            )
        else:
            actual_m = profile.get("margins_in") or {}
            mismatches = []
            for side in ("top_in", "bottom_in", "left_in", "right_in"):
                a_v = actual_m.get(side)
                e_v = expected_margins.get(side)
                if a_v is not None and e_v is not None and abs(float(a_v) - float(e_v)) > 0.15:
                    mismatches.append(f"{side}={a_v} in (expected ~{e_v} in)")
            if mismatches:
                findings.append(
                    _make_finding(
                        rule_id="FMT_PAGE_MARGINS",
                        requirement_key="page_margins",
                        status=deviation_status,
                        severity="medium",
                        explanation=f"Document margins differ from {source_label} reference: {', '.join(mismatches)}.",
                        actual_value=actual_m,
                        expected_value=expected_margins,
                    )
                )
            else:
                findings.append(
                    _make_finding(
                        rule_id="FMT_PAGE_MARGINS",
                        requirement_key="page_margins",
                        status="PASS",
                        severity="info",
                        explanation=f"Document margins match {source_label} reference within tolerance.",
                        actual_value=actual_m,
                        expected_value=expected_margins,
                    )
                )

    # 3. Column layout
    expected_col = specs.get("column_layout")
    actual_col = profile.get("column_layout")
    if expected_col:
        if not actual_col:
            findings.append(
                _make_finding(
                    rule_id="FMT_COLUMN_LAYOUT",
                    requirement_key="column_layout",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Column layout could not be determined.",
                    expected_value={"column_layout": expected_col},
                )
            )
        elif actual_col == expected_col:
            findings.append(
                _make_finding(
                    rule_id="FMT_COLUMN_LAYOUT",
                    requirement_key="column_layout",
                    status="PASS",
                    severity="info",
                    explanation=f"Detected '{actual_col}' layout, matching {source_label}.",
                    actual_value={"column_layout": actual_col, "column_count": profile.get("column_count")},
                    expected_value={"column_layout": expected_col},
                )
            )
        else:
            findings.append(
                _make_finding(
                    rule_id="FMT_COLUMN_LAYOUT",
                    requirement_key="column_layout",
                    status=deviation_status,
                    severity="medium",
                    explanation=f"Manuscript uses '{actual_col}' layout, whereas {source_label} expects '{expected_col}'.",
                    actual_value={"column_layout": actual_col, "column_count": profile.get("column_count")},
                    expected_value={"column_layout": expected_col},
                )
            )

    # 4. Font family
    expected_font = specs.get("font_family")
    actual_font = profile.get("dominant_font_family")
    if expected_font:
        if not actual_font:
            findings.append(
                _make_finding(
                    rule_id="FMT_FONT_FAMILY",
                    requirement_key="font_family",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Dominant font family could not be determined from the manuscript.",
                    expected_value={"font_family": expected_font},
                )
            )
        elif _font_matches(actual_font, expected_font):
            findings.append(
                _make_finding(
                    rule_id="FMT_FONT_FAMILY",
                    requirement_key="font_family",
                    status="PASS",
                    severity="info",
                    explanation=f"Dominant font family '{actual_font}' is consistent with {source_label} ({expected_font}).",
                    actual_value={"font_family": actual_font},
                    expected_value={"font_family": expected_font},
                )
            )
        else:
            findings.append(
                _make_finding(
                    rule_id="FMT_FONT_FAMILY",
                    requirement_key="font_family",
                    status="WARNING" if is_ieee_baseline else "ISSUE",
                    severity="medium",
                    explanation=f"Dominant font family is '{actual_font}', whereas {source_label} recommends '{expected_font}'.",
                    actual_value={"font_family": actual_font},
                    expected_value={"font_family": expected_font},
                )
            )

    # 5. Body font size
    expected_pt = specs.get("body_font_size_pt")
    actual_pt = profile.get("dominant_font_size_pt")
    if expected_pt is not None:
        if actual_pt is None:
            findings.append(
                _make_finding(
                    rule_id="FMT_FONT_SIZE",
                    requirement_key="font_size",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Dominant body font size could not be determined.",
                    expected_value={"font_size_pt": expected_pt},
                )
            )
        elif abs(float(actual_pt) - float(expected_pt)) <= 0.6:
            findings.append(
                _make_finding(
                    rule_id="FMT_FONT_SIZE",
                    requirement_key="font_size",
                    status="PASS",
                    severity="info",
                    explanation=f"Dominant font size ({actual_pt} pt) matches {source_label} ({expected_pt} pt).",
                    actual_value={"font_size_pt": actual_pt},
                    expected_value={"font_size_pt": expected_pt},
                )
            )
        else:
            findings.append(
                _make_finding(
                    rule_id="FMT_FONT_SIZE",
                    requirement_key="font_size",
                    status=deviation_status,
                    severity="medium",
                    explanation=f"Dominant font size is {actual_pt} pt, whereas {source_label} expects {expected_pt} pt.",
                    actual_value={"font_size_pt": actual_pt},
                    expected_value={"font_size_pt": expected_pt},
                )
            )

    # 6. Line spacing
    expected_ls = specs.get("line_spacing")
    if expected_ls is not None:
        if not profile.get("line_spacing_verifiable"):
            findings.append(
                _make_finding(
                    rule_id="FMT_LINE_SPACING",
                    requirement_key="line_spacing",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Line spacing cannot be reliably verified from this document format.",
                    expected_value={"line_spacing": expected_ls},
                    limitation="Line spacing was not explicitly specified in Normal style or PDF spans.",
                )
            )
        else:
            actual_ls = float(profile["line_spacing"])
            if abs(actual_ls - float(expected_ls)) <= 0.15:
                findings.append(
                    _make_finding(
                        rule_id="FMT_LINE_SPACING",
                        requirement_key="line_spacing",
                        status="PASS",
                        severity="info",
                        explanation=f"Line spacing ({actual_ls}) matches {source_label} ({expected_ls}).",
                        actual_value={"line_spacing": actual_ls},
                        expected_value={"line_spacing": expected_ls},
                    )
                )
            else:
                findings.append(
                    _make_finding(
                        rule_id="FMT_LINE_SPACING",
                        requirement_key="line_spacing",
                        status="WARNING",
                        severity="low",
                        explanation=f"Line spacing is {actual_ls}, whereas {source_label} expects {expected_ls}.",
                        actual_value={"line_spacing": actual_ls},
                        expected_value={"line_spacing": expected_ls},
                    )
                )

    # 7. Keywords / Index Terms presence
    has_keywords = bool(paper_props.get("has_keywords"))
    if has_keywords:
        findings.append(
            _make_finding(
                rule_id="FMT_KEYWORDS_PRESENT",
                requirement_key="keywords_requirements",
                status="PASS",
                severity="info",
                explanation="Keywords / Index Terms block was detected in the manuscript.",
                actual_value={"has_keywords": True},
            )
        )
    else:
        findings.append(
            _make_finding(
                rule_id="FMT_KEYWORDS_PRESENT",
                requirement_key="keywords_requirements",
                status="WARNING",
                severity="low",
                explanation=f"No explicit 'Keywords' or 'Index Terms' block was detected (expected under {source_label} formatting).",
                actual_value={"has_keywords": False},
            )
        )

    # 8. Citation style consistency
    expected_cite = specs.get("citation_style")
    actual_cite = paper_props.get("detected_citation_style")
    if expected_cite and actual_cite and actual_cite != "unknown":
        if actual_cite == expected_cite:
            findings.append(
                _make_finding(
                    rule_id="FMT_CITATION_STYLE",
                    requirement_key="citation_style",
                    status="PASS",
                    severity="info",
                    explanation=f"Detected '{actual_cite}' in-text citation style, consistent with {source_label}.",
                    actual_value={"citation_style": actual_cite},
                    expected_value={"citation_style": expected_cite},
                )
            )
        else:
            findings.append(
                _make_finding(
                    rule_id="FMT_CITATION_STYLE",
                    requirement_key="citation_style",
                    status="WARNING",
                    severity="medium",
                    explanation=f"Detected '{actual_cite}' citation style, whereas {source_label} typically uses '{expected_cite}' citations (e.g., [1]).",
                    actual_value={"citation_style": actual_cite},
                    expected_value={"citation_style": expected_cite},
                )
            )

    return findings
