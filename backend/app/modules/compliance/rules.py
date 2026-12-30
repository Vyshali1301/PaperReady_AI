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
        anon_signals = paper_props.get("anonymization_signals") or {}
        hf_texts = anon_signals.get("header_footer_texts") or []
        xml_authors = anon_signals.get("xml_comment_authors") or []
        visible_cues = anon_signals.get("visible_author_cues") or []

        meta_ev = [
            {
                "conference_evidence_id": None,
                "document_analysis_id": paper_props.get("document_analysis_id"),
                "evidence_type": "document_metadata",
                "source_reference": f"document:{paper_props.get('document_id')}:core_properties",
                "excerpt": (
                    f"author={author_meta!r}, last_modified_by={mod_by_meta!r}, "
                    f"headers_footers={len(hf_texts)}, xml_authors={xml_authors!r}, visible_cues={len(visible_cues)}"
                ),
            }
        ]
        exposed = [k for k, v in (("author", author_meta), ("last_modified_by", mod_by_meta)) if v]
        if xml_authors:
            exposed.append("revision_or_comment_author")
        if visible_cues:
            exposed.append("visible_email_or_affiliation")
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
                    f"Document properties or visible pre-abstract text contain potential author-identifying signals ({', '.join(exposed)}) "
                    "while the conference specifies double-blind/anonymized review."
                ),
                actual_value={
                    "exposed_metadata_fields": exposed,
                    "header_footer_count": len(hf_texts),
                    "visible_author_cues": visible_cues,
                },
                limitation="Core properties, headers/footers, XML revision authors, and pre-abstract affiliation/email cues are checked; embedded images and full-body self-citations are not verified.",
                extra_evidence=meta_ev,
            )

        return _result(
            rule_id="RULE_ANONYMIZATION_METADATA",
            status="PASS",
            severity="info",
            explanation="No author, last_modified_by, XML revision author, or visible affiliation/email cues were detected in inspected metadata or pre-abstract blocks.",
            actual_value={"exposed_metadata_fields": [], "header_footer_count": len(hf_texts)},
            limitation="Inspected core properties, headers/footers, and pre-abstract blocks; embedded images and full-body self-citations are not verified.",
            extra_evidence=meta_ev,
        )

    # 6. Conference-specific formatting & layout requirements
    if norm_req.evaluable and norm_req.category == "formatting":
        profile = paper_props.get("formatting_profile") or {}
        exp = norm_req.expected_value or {}
        doc_ev = [
            {
                "conference_evidence_id": None,
                "document_analysis_id": paper_props.get("document_analysis_id"),
                "evidence_type": "document_formatting",
                "source_reference": f"document:{paper_props.get('document_id')}:formatting_profile",
                "excerpt": f"source_format={profile.get('source_format')}",
            }
        ]

        if norm_req.requirement_key == "paper_word_limit" and isinstance(exp.get("max_words"), int):
            max_w = exp["max_words"]
            actual_w = int(paper_props.get("total_word_count") or 0)
            diff = actual_w - max_w
            return _result(
                rule_id="RULE_PAPER_WORD_LIMIT",
                status="PASS" if diff <= 0 else "ISSUE",
                severity="info" if diff <= 0 else "high",
                explanation=(
                    f"Manuscript word count ({actual_w}) is within the limit of {max_w} words."
                    if diff <= 0
                    else f"Manuscript word count ({actual_w}) exceeds the conference limit of {max_w} words by {diff} words."
                ),
                actual_value={"total_word_count": actual_w, "unit": "words"},
                extra_evidence=doc_ev,
            )

        if norm_req.requirement_key in ("max_page_count", "page_limit", "page_count_range"):
            if not profile.get("page_count_verifiable") or profile.get("page_count") is None:
                return _result(
                    rule_id="RULE_PAGE_LIMIT",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Exact rendered page count cannot be verified from DOCX XML without a layout engine.",
                    actual_value={"page_count": None, "source_format": profile.get("source_format")},
                    limitation="Upload a PDF copy or check rendered page count in Word before submission.",
                    extra_evidence=doc_ev,
                )
            actual_p = int(profile["page_count"])
            max_p = exp.get("max_pages") or exp.get("pages")
            min_p = exp.get("min_pages")
            if max_p is not None and actual_p > int(max_p):
                return _result(
                    rule_id="RULE_PAGE_LIMIT",
                    status="ISSUE",
                    severity="high",
                    explanation=f"PDF has {actual_p} pages, exceeding the conference limit of {max_p} pages.",
                    actual_value={"page_count": actual_p},
                    extra_evidence=doc_ev,
                )
            if min_p is not None and actual_p < int(min_p):
                return _result(
                    rule_id="RULE_PAGE_LIMIT",
                    status="ISSUE",
                    severity="medium",
                    explanation=f"PDF has {actual_p} pages, below the minimum of {min_p} pages.",
                    actual_value={"page_count": actual_p},
                    extra_evidence=doc_ev,
                )
            return _result(
                rule_id="RULE_PAGE_LIMIT",
                status="PASS",
                severity="info",
                explanation=f"PDF page count ({actual_p}) satisfies the conference page requirement.",
                actual_value={"page_count": actual_p},
                extra_evidence=doc_ev,
            )

        if norm_req.requirement_key == "paper_size" and exp.get("paper_size"):
            actual_ps = profile.get("page_size")
            expected_ps = str(exp["paper_size"])
            if not actual_ps:
                return _result(
                    rule_id="RULE_PAPER_SIZE",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Manuscript paper size could not be determined.",
                    extra_evidence=doc_ev,
                )
            ok = actual_ps.lower() == expected_ps.lower()
            return _result(
                rule_id="RULE_PAPER_SIZE",
                status="PASS" if ok else "ISSUE",
                severity="info" if ok else "medium",
                explanation=(
                    f"Paper size '{actual_ps}' matches conference requirement '{expected_ps}'."
                    if ok
                    else f"Paper size is '{actual_ps}', whereas conference requires '{expected_ps}'."
                ),
                actual_value={"paper_size": actual_ps},
                extra_evidence=doc_ev,
            )

        if norm_req.requirement_key == "column_layout" and exp.get("column_layout"):
            actual_col = profile.get("column_layout")
            expected_col = str(exp["column_layout"])
            if not actual_col:
                return _result(
                    rule_id="RULE_COLUMN_LAYOUT",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Manuscript column layout could not be determined.",
                    extra_evidence=doc_ev,
                )
            ok = actual_col == expected_col
            return _result(
                rule_id="RULE_COLUMN_LAYOUT",
                status="PASS" if ok else "ISSUE",
                severity="info" if ok else "medium",
                explanation=(
                    f"Column layout '{actual_col}' matches conference requirement '{expected_col}'."
                    if ok
                    else f"Manuscript uses '{actual_col}' layout, whereas conference requires '{expected_col}'."
                ),
                actual_value={"column_layout": actual_col},
                extra_evidence=doc_ev,
            )

        if norm_req.requirement_key == "font_family" and exp.get("font_family"):
            actual_f = profile.get("dominant_font_family")
            expected_f = str(exp["font_family"])
            if not actual_f:
                return _result(
                    rule_id="RULE_FONT_FAMILY",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Dominant font family could not be determined.",
                    extra_evidence=doc_ev,
                )
            ok = expected_f.lower() in actual_f.lower() or actual_f.lower() in expected_f.lower()
            return _result(
                rule_id="RULE_FONT_FAMILY",
                status="PASS" if ok else "ISSUE",
                severity="info" if ok else "medium",
                explanation=(
                    f"Dominant font '{actual_f}' matches conference requirement '{expected_f}'."
                    if ok
                    else f"Dominant font is '{actual_f}', whereas conference specifies '{expected_f}'."
                ),
                actual_value={"font_family": actual_f},
                extra_evidence=doc_ev,
            )

        if norm_req.requirement_key == "font_size" and exp.get("font_size") is not None:
            actual_pt = profile.get("dominant_font_size_pt")
            expected_pt = float(exp["font_size"])
            if actual_pt is None:
                return _result(
                    rule_id="RULE_FONT_SIZE",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Dominant font size could not be determined.",
                    extra_evidence=doc_ev,
                )
            ok = abs(float(actual_pt) - expected_pt) <= 0.6
            return _result(
                rule_id="RULE_FONT_SIZE",
                status="PASS" if ok else "ISSUE",
                severity="info" if ok else "medium",
                explanation=(
                    f"Dominant font size ({actual_pt} pt) matches conference requirement ({expected_pt} pt)."
                    if ok
                    else f"Dominant font size is {actual_pt} pt, whereas conference requires {expected_pt} pt."
                ),
                actual_value={"font_size_pt": actual_pt},
                extra_evidence=doc_ev,
            )

        if norm_req.requirement_key == "line_spacing" and exp.get("line_spacing") is not None:
            if not profile.get("line_spacing_verifiable") or profile.get("line_spacing") is None:
                return _result(
                    rule_id="RULE_LINE_SPACING",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Line spacing could not be reliably verified from this document format.",
                    extra_evidence=doc_ev,
                )
            actual_ls = float(profile["line_spacing"])
            expected_ls = float(exp["line_spacing"]) if isinstance(exp["line_spacing"], (int, float)) else None
            if expected_ls is None:
                return _result(
                    rule_id="RULE_LINE_SPACING",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Conference line spacing value could not be compared numerically.",
                    actual_value={"line_spacing": actual_ls},
                    extra_evidence=doc_ev,
                )
            ok = abs(actual_ls - expected_ls) <= 0.15
            return _result(
                rule_id="RULE_LINE_SPACING",
                status="PASS" if ok else "ISSUE",
                severity="info" if ok else "medium",
                explanation=(
                    f"Line spacing ({actual_ls}) matches conference requirement ({expected_ls})."
                    if ok
                    else f"Line spacing is {actual_ls}, whereas conference requires {expected_ls}."
                ),
                actual_value={"line_spacing": actual_ls},
                extra_evidence=doc_ev,
            )

        if norm_req.requirement_key == "page_margins":
            if not profile.get("margins_verifiable"):
                return _result(
                    rule_id="RULE_PAGE_MARGINS",
                    status="UNKNOWN",
                    severity="info",
                    explanation="Page margins cannot be reliably verified from this file format.",
                    extra_evidence=doc_ev,
                )
            actual_m = profile.get("margins_in") or {}
            if "margin" in exp:
                target_in = float(exp["margin"])
                if exp.get("unit") == "cm":
                    target_in = round(target_in / 2.54, 2)
                elif exp.get("unit") == "mm":
                    target_in = round(target_in / 25.4, 2)
                expected_m = {s: target_in for s in ("top_in", "bottom_in", "left_in", "right_in")}
            else:
                expected_m = exp
            mismatches = [
                f"{s}={actual_m.get(s)} in (expected {expected_m.get(s)} in)"
                for s in ("top_in", "bottom_in", "left_in", "right_in")
                if actual_m.get(s) is not None and expected_m.get(s) is not None and abs(float(actual_m[s]) - float(expected_m[s])) > 0.15
            ]
            return _result(
                rule_id="RULE_PAGE_MARGINS",
                status="ISSUE" if mismatches else "PASS",
                severity="medium" if mismatches else "info",
                explanation=(
                    f"Document margins differ from conference requirement: {', '.join(mismatches)}."
                    if mismatches
                    else "Document margins match conference requirements within tolerance."
                ),
                actual_value=actual_m,
                extra_evidence=doc_ev,
            )

        if norm_req.requirement_key == "citation_style" and exp.get("citation_style"):
            actual_cite = paper_props.get("detected_citation_style") or "unknown"
            exp_style_str = str(exp["citation_style"]).lower()
            expected_kind = "numeric" if any(k in exp_style_str for k in ("ieee", "number", "vancouver")) else "author_year"
            if actual_cite == "unknown":
                return _result(
                    rule_id="RULE_CITATION_STYLE",
                    status="UNKNOWN",
                    severity="info",
                    explanation="In-text citation style could not be determined.",
                    extra_evidence=doc_ev,
                )
            ok = actual_cite == expected_kind
            return _result(
                rule_id="RULE_CITATION_STYLE",
                status="PASS" if ok else "ISSUE",
                severity="info" if ok else "medium",
                explanation=(
                    f"Detected '{actual_cite}' citations match conference style '{exp['citation_style']}'."
                    if ok
                    else f"Detected '{actual_cite}' citations, whereas conference specifies '{exp['citation_style']}'."
                ),
                actual_value={"detected_citation_style": actual_cite},
                extra_evidence=doc_ev,
            )

        if norm_req.requirement_key == "required_sections" and exp.get("sections"):
            sec_status = paper_props.get("expected_sections_status") or {}
            missing = [s for s in exp["sections"] if sec_status.get(s) is False]
            return _result(
                rule_id="RULE_REQUIRED_SECTIONS",
                status="ISSUE" if missing else "PASS",
                severity="high" if missing else "info",
                explanation=(
                    f"Missing required conference section(s): {', '.join(missing)}."
                    if missing
                    else "All conference-required sections were detected."
                ),
                actual_value={"missing_sections": missing},
                extra_evidence=doc_ev,
            )

        if norm_req.requirement_key == "keywords_requirements":
            has_kw = bool(paper_props.get("has_keywords"))
            return _result(
                rule_id="RULE_KEYWORDS_REQUIRED",
                status="PASS" if has_kw else "ISSUE",
                severity="info" if has_kw else "medium",
                explanation=(
                    "Keywords / Index Terms block detected."
                    if has_kw
                    else "No Keywords / Index Terms block was detected, though required by conference guidelines."
                ),
                actual_value={"has_keywords": has_kw},
                extra_evidence=doc_ev,
            )

    # 7. Non-manuscript / unsupported requirements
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
