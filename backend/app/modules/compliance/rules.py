from typing import Any

from app.modules.compliance.normalizer import NON_MANUSCRIPT_KEYS, NormalizedRequirement

COMPLIANCE_RULE_VERSION = "phase5-v1"

FORMAT_EXTENSION_MAP: dict[str, str] = {
    "pdf": ".pdf",
    "docx": ".docx",
    "microsoft word": ".docx",
    "word": ".docx",
    "latex": ".tex",
    "tex": ".tex",
}


def evaluate_normalized_requirement(
    norm_req: NormalizedRequirement,
    paper_props: dict[str, Any],
    *,
    has_explicit_anonymization_instruction: bool = False,
    rule_version: str = COMPLIANCE_RULE_VERSION,
) -> dict[str, Any]:
    """Deterministically evaluate one NormalizedRequirement against extracted paper properties."""
    base_evidence = [
        {
            "conference_evidence_id": ev.get("conference_evidence_id"),
            "document_analysis_id": None,
            "evidence_type": "conference_source",
            "source_reference": ev.get("source_url") or "unknown_source",
            "excerpt": ev.get("supporting_excerpt") or norm_req.raw_text,
        }
        for ev in norm_req.evidence_refs
    ]

    def _result(
        *,
        rule_id: str,
        status: str,
        severity: str,
        explanation: str,
        actual_value: dict[str, Any] | None = None,
        comparison_details: dict[str, Any] | None = None,
        limitation: str | None = None,
        extra_evidence: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        ev_list = list(base_evidence)
        if extra_evidence:
            ev_list.extend(extra_evidence)
        return {
            "conference_requirement_id": norm_req.conference_requirement_id,
            "rule_id": rule_id,
            "rule_version": rule_version,
            "category": norm_req.category,
            "requirement_key": norm_req.requirement_key,
            "status": status,
            "severity": severity,
            "explanation": explanation,
            "actual_value": actual_value,
            "expected_value": norm_req.expected_value,
            "comparison_details": comparison_details,
            "limitation": limitation,
            "evidence_items": ev_list,
        }

    # 1. Conflicting / Uncertain / Unknown conference requirements
    if norm_req.verification_status == "CONFLICTING":
        return _result(
            rule_id="RULE_CONFLICTING_REQUIREMENT",
            status="WARNING",
            severity="medium",
            explanation=f"Conflicting official conference sources were found for '{norm_req.requirement_key}'.",
            limitation="Cannot determine compliance deterministically while official conference pages conflict.",
        )

    if norm_req.verification_status in ("UNCERTAIN", "UNKNOWN") and not norm_req.evaluable:
        return _result(
            rule_id="RULE_UNVERIFIED_REQUIREMENT",
            status="UNKNOWN",
            severity="info",
            explanation=norm_req.unsupported_reason or f"Conference requirement '{norm_req.requirement_key}' is '{norm_req.verification_status}'.",
            limitation="Conference requirement could not be verified reliably from source pages.",
        )

    # 2. Deadline rules
    if norm_req.category == "deadline":
        if norm_req.verification_status == "EXPIRED":
            return _result(
                rule_id="RULE_DEADLINE_EXPIRED",
                status="ISSUE",
                severity="high",
                explanation=f"Conference deadline '{norm_req.requirement_key}' has passed according to the extraction reference timestamp.",
                comparison_details={"verification_status": "EXPIRED"},
            )
        return _result(
            rule_id="RULE_DEADLINE_TIMELINE",
            status="NOT_APPLICABLE",
            severity="info",
            explanation=f"Deadline '{norm_req.requirement_key}' is informational timeline metadata and not a static manuscript property.",
            comparison_details={"verification_status": norm_req.verification_status},
        )

    # 3. Abstract word limit
    if norm_req.requirement_key == "abstract_word_limit" and norm_req.evaluable:
        max_words = int(norm_req.expected_value["max_words"])
        actual_words = paper_props.get("abstract_word_count")
        analysis_ev = [
            {
                "conference_evidence_id": None,
                "document_analysis_id": paper_props.get("document_analysis_id"),
                "evidence_type": "paper_analysis",
                "source_reference": f"section:{paper_props.get('abstract_heading') or 'abstract'}",
                "excerpt": f"Extracted abstract word_count={actual_words}",
            }
        ]
        if actual_words is None:
            return _result(
                rule_id="RULE_ABSTRACT_WORD_LIMIT",
                status="UNKNOWN",
                severity="medium",
                explanation="Abstract section was not detected in the manuscript, so abstract word limit cannot be verified.",
                actual_value={"abstract_word_count": None},
                limitation="Requires an identifiable Abstract section in Phase 3 analysis.",
                extra_evidence=analysis_ev,
            )

        diff = actual_words - max_words
        if diff <= 0:
            return _result(
                rule_id="RULE_ABSTRACT_WORD_LIMIT",
                status="PASS",
                severity="info",
                explanation=f"Abstract contains {actual_words} words, within the conference limit of {max_words} words.",
                actual_value={"abstract_word_count": actual_words, "unit": "words"},
                comparison_details={"operator": "<=", "margin_remaining": abs(diff)},
                extra_evidence=analysis_ev,
            )
        return _result(
            rule_id="RULE_ABSTRACT_WORD_LIMIT",
            status="ISSUE",
            severity="high",
            explanation=f"Abstract contains {actual_words} words, exceeding the verified limit of {max_words} words by {diff} words.",
            actual_value={"abstract_word_count": actual_words, "unit": "words"},
            comparison_details={"operator": "<=", "excess_words": diff},
            extra_evidence=analysis_ev,
        )

    # 4. Accepted file formats
    if norm_req.requirement_key == "accepted_file_formats" and norm_req.evaluable:
        raw_formats = norm_req.expected_value.get("formats", [])
        accepted_exts = sorted(
            {
                FORMAT_EXTENSION_MAP[f.strip().lower()]
                for f in raw_formats
                if f.strip().lower() in FORMAT_EXTENSION_MAP
            }
        )
        actual_ext = paper_props.get("file_extension") or ""
        doc_ev = [
            {
                "conference_evidence_id": None,
                "document_analysis_id": paper_props.get("document_analysis_id"),
                "evidence_type": "document_metadata",
                "source_reference": f"document:{paper_props.get('document_id')}",
                "excerpt": f"Uploaded file_extension={actual_ext}",
            }
        ]
        if not accepted_exts or not actual_ext:
            return _result(
                rule_id="RULE_ACCEPTED_FILE_FORMATS",
                status="UNKNOWN",
                severity="info",
                explanation="Accepted file formats or uploaded file extension could not be normalized.",
                actual_value={"file_extension": actual_ext},
                extra_evidence=doc_ev,
            )
        if actual_ext in accepted_exts:
            return _result(
                rule_id="RULE_ACCEPTED_FILE_FORMATS",
                status="PASS",
                severity="info",
                explanation=f"Uploaded manuscript format '{actual_ext}' is among accepted formats ({', '.join(accepted_exts)}).",
                actual_value={"file_extension": actual_ext},
                comparison_details={"accepted_extensions": accepted_exts},
                extra_evidence=doc_ev,
            )
        return _result(
            rule_id="RULE_ACCEPTED_FILE_FORMATS",
            status="ISSUE",
            severity="high",
            explanation=f"Uploaded manuscript format '{actual_ext}' is not in the conference's accepted formats ({', '.join(accepted_exts)}).",
            actual_value={"file_extension": actual_ext},
            comparison_details={"accepted_extensions": accepted_exts},
            extra_evidence=doc_ev,
        )

    # 5. Double-blind / Anonymization metadata checks
    if norm_req.requirement_key in ("review_anonymity_policy", "anonymization_instruction") and norm_req.evaluable:
        policy = (norm_req.expected_value or {}).get("policy")
        if policy in ("single-blind", "open-review"):
            return _result(
                rule_id="RULE_ANONYMIZATION_METADATA",
                status="NOT_APPLICABLE",
                severity="info",
                explanation=f"Conference uses '{policy}' review; author-anonymization check is not required.",
            )

        author_meta = paper_props.get("metadata_author")
        mod_by_meta = paper_props.get("metadata_last_modified_by")
        meta_ev = [
            {
                "conference_evidence_id": None,
                "document_analysis_id": paper_props.get("document_analysis_id"),
                "evidence_type": "document_metadata",
                "source_reference": f"document:{paper_props.get('document_id')}:core_properties",
                "excerpt": f"author={author_meta!r}, last_modified_by={mod_by_meta!r}",
            }
        ]
        exposed = [k for k, v in (("author", author_meta), ("last_modified_by", mod_by_meta)) if v]
        if exposed:
            is_explicit = (
                norm_req.requirement_key == "anonymization_instruction"
                or has_explicit_anonymization_instruction
            )
            return _result(
                rule_id="RULE_ANONYMIZATION_METADATA",
                status="ISSUE" if is_explicit else "WARNING",
                severity="high" if is_explicit else "medium",
                explanation=(
                    f"DOCX core properties contain identifying metadata ({', '.join(exposed)}) "
                    "while the conference specifies double-blind/anonymized review."
                ),
                actual_value={"exposed_metadata_fields": exposed},
                limitation="Body-text author names, headers/footers, and hidden XML properties are not inspected in Phase 5.",
                extra_evidence=meta_ev,
            )

        return _result(
            rule_id="RULE_ANONYMIZATION_METADATA",
            status="PASS",
            severity="info",
            explanation="No author or last_modified_by metadata was found in DOCX core properties.",
            actual_value={"exposed_metadata_fields": []},
            limitation="Only DOCX core properties (author, last_modified_by) are checked; body text and headers are not verified for author identity.",
            extra_evidence=meta_ev,
        )

    # 6. Non-manuscript / unsupported requirements
    if norm_req.requirement_key in NON_MANUSCRIPT_KEYS:
        return _result(
            rule_id="RULE_NON_MANUSCRIPT_REQUIREMENT",
            status="NOT_APPLICABLE",
            severity="info",
            explanation=norm_req.unsupported_reason or "External conference requirement not evaluated against static DOCX.",
            limitation="Cannot be verified from static DOCX inspection.",
        )

    return _result(
        rule_id="RULE_UNSUPPORTED_REQUIREMENT",
        status="UNKNOWN",
        severity="info",
        explanation=norm_req.unsupported_reason or f"No deterministic evaluator exists for '{norm_req.requirement_key}'.",
        limitation="Evaluation skipped because required manuscript properties or formatting parsers are not implemented.",
    )


def build_intrinsic_paper_findings(
    paper_props: dict[str, Any],
    *,
    rule_version: str = COMPLIANCE_RULE_VERSION,
) -> list[dict[str, Any]]:
    """Surface key Phase 3 intrinsic manuscript findings without duplicating PASS noise."""
    surfaced_ids = {
        "struct-missing-core-sections",
        "struct-no-headings",
        "cite-unmatched-in-text",
        "xref-missing-targets",
        "xref-unreferenced-figures",
        "xref-unreferenced-tables",
    }
    results: list[dict[str, Any]] = []
    for f in paper_props.get("analysis_findings", []):
        fid = f.get("finding_id")
        if fid in surfaced_ids and f.get("status") in ("ISSUE", "WARNING"):
            results.append(
                {
                    "conference_requirement_id": None,
                    "rule_id": f"INTRINSIC_{fid.upper().replace('-', '_')}",
                    "rule_version": rule_version,
                    "category": "intrinsic_manuscript_quality",
                    "requirement_key": fid,
                    "status": f["status"],
                    "severity": f.get("severity", "medium"),
                    "explanation": f.get("detailed_explanation") or f.get("short_description"),
                    "actual_value": {"evidence": f.get("evidence", []), "location": f.get("location")},
                    "expected_value": None,
                    "comparison_details": {"source_module": f.get("module_name")},
                    "limitation": f.get("limitations"),
                    "evidence_items": [
                        {
                            "conference_evidence_id": None,
                            "document_analysis_id": paper_props.get("document_analysis_id"),
                            "evidence_type": "paper_analysis",
                            "source_reference": f"phase3:{f.get('module_name')}:{fid}",
                            "excerpt": f.get("short_description") or "",
                        }
                    ],
                }
            )
    return results
