from typing import Any

RECOMMENDATION_RULE_VERSION = "phase5-v1"


def generate_recommendations(
    findings: list[dict[str, Any]],
    *,
    rule_version: str = RECOMMENDATION_RULE_VERSION,
) -> list[dict[str, Any]]:
    """Deterministically generate actionable recommendations from established findings."""
    recommendations: list[dict[str, Any]] = []

    for idx, finding in enumerate(findings):
        status = finding.get("status")
        if status not in ("ISSUE", "WARNING"):
            continue

        rule_id = finding.get("rule_id", "")
        req_key = finding.get("requirement_key", "")
        comp = finding.get("comparison_details") or {}
        actual = finding.get("actual_value") or {}
        expected = finding.get("expected_value") or {}
        ev_refs = [
            f"{ev.get('evidence_type')}: {ev.get('source_reference')}"
            for ev in finding.get("evidence_items", [])
            if ev.get("source_reference")
        ]

        priority = "high" if status == "ISSUE" else "medium"
        affected_area = finding.get("category") or "general"
        suggested_action: str | None = None
        explanation: str = finding.get("explanation", "")

        if rule_id == "RULE_ABSTRACT_WORD_LIMIT":
            excess = comp.get("excess_words")
            max_w = expected.get("max_words")
            affected_area = "abstract"
            suggested_action = (
                f"Reduce the abstract by at least {excess} words to satisfy the {max_w}-word conference limit."
            )
        elif rule_id == "RULE_ACCEPTED_FILE_FORMATS":
            exts = comp.get("accepted_extensions", [])
            affected_area = "submission_format"
            suggested_action = (
                f"Convert or export the manuscript to an accepted format ({', '.join(exts)}) prior to submission."
            )
        elif rule_id == "RULE_ANONYMIZATION_METADATA":
            fields = actual.get("exposed_metadata_fields", [])
            affected_area = "anonymization"
            suggested_action = (
                f"Remove identifying DOCX document properties ({', '.join(fields)}) before double-blind submission."
            )
        elif rule_id == "RULE_DEADLINE_EXPIRED":
            affected_area = "conference_deadline"
            suggested_action = (
                f"Confirm whether '{req_key}' has been extended or select an active conference edition."
            )
        elif rule_id == "RULE_CONFLICTING_REQUIREMENT":
            affected_area = f"conference_requirement:{req_key}"
            suggested_action = (
                f"Manually verify '{req_key}' on the official conference website because extracted sources conflict."
            )
        elif rule_id == "INTRINSIC_STRUCT_MISSING_CORE_SECTIONS":
            affected_area = "paper_structure"
            suggested_action = "Verify that all expected core sections (Abstract, Introduction, Methodology, Results, Conclusion, References) are present and clearly headed."
        elif rule_id == "INTRINSIC_STRUCT_NO_HEADINGS":
            affected_area = "paper_structure"
            suggested_action = "Add clear section headings using standard Word Heading styles."
        elif rule_id == "INTRINSIC_CITE_UNMATCHED_IN_TEXT":
            affected_area = "citations"
            suggested_action = "Add matching bibliography entries in References or correct the unmatched in-text citation keys."
        elif rule_id == "INTRINSIC_XREF_MISSING_TARGETS":
            affected_area = "figures_tables"
            suggested_action = "Ensure every in-text Figure/Table reference corresponds to a uniquely numbered caption."
        elif rule_id in ("INTRINSIC_XREF_UNREFERENCED_FIGURES", "INTRINSIC_XREF_UNREFERENCED_TABLES"):
            affected_area = "figures_tables"
            suggested_action = "Add explicit in-text callouts for every unreferenced figure or table."

        if suggested_action:
            recommendations.append(
                {
                    "finding_index": idx,
                    "rule_id": f"REC_{rule_id}",
                    "rule_version": rule_version,
                    "priority": priority,
                    "affected_area": affected_area,
                    "suggested_action": suggested_action,
                    "explanation": explanation,
                    "supporting_evidence": ev_refs,
                }
            )

    return recommendations
