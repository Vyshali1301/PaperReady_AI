from typing import Any


def build_compliance_report(
    *,
    assessment: Any,
    document: Any,
    conference: Any,
    edition: Any,
) -> dict[str, Any]:
    """Build a structured compliance report strictly from persisted assessment data."""
    findings_by_category: dict[str, list[dict[str, Any]]] = {}
    unknown_or_unevaluable: list[dict[str, Any]] = []
    evidence_references: list[dict[str, Any]] = []

    for f in assessment.findings:
        f_dict = {
            "id": str(f.id),
            "rule_id": f.rule_id,
            "rule_version": f.rule_version,
            "category": f.category,
            "requirement_key": f.requirement_key,
            "status": f.status,
            "severity": f.severity,
            "explanation": f.explanation,
            "actual_value": f.actual_value,
            "expected_value": f.expected_value,
            "comparison_details": f.comparison_details,
            "limitation": f.limitation,
        }
        findings_by_category.setdefault(f.category, []).append(f_dict)
        if f.status in ("UNKNOWN", "WARNING"):
            unknown_or_unevaluable.append(f_dict)
        for ev in f.evidence_items:
            evidence_references.append(
                {
                    "finding_id": str(f.id),
                    "evidence_type": ev.evidence_type,
                    "source_reference": ev.source_reference,
                    "excerpt": ev.excerpt,
                }
            )

    priority_order = {"high": 0, "medium": 1, "low": 2}
    recs_sorted = sorted(
        assessment.recommendations,
        key=lambda r: priority_order.get(r.priority, 9),
    )
    recommendations_by_priority: dict[str, list[dict[str, Any]]] = {}
    for rec in recs_sorted:
        r_dict = {
            "id": str(rec.id),
            "finding_id": str(rec.finding_id),
            "rule_id": rec.rule_id,
            "priority": rec.priority,
            "affected_area": rec.affected_area,
            "suggested_action": rec.suggested_action,
            "explanation": rec.explanation,
            "supporting_evidence": rec.supporting_evidence or [],
        }
        recommendations_by_priority.setdefault(rec.priority, []).append(r_dict)

    readiness = assessment.readiness
    advisory_warnings = sum(
        1
        for f in assessment.findings
        if f.status == "WARNING"
        and f.category == "formatting_baseline"
        and isinstance(f.comparison_details, dict)
        and f.comparison_details.get("selection_mode") in ("IEEE_DEFAULT", "IEEE_PROVISIONAL")
    )
    advisory_passes = sum(
        1
        for f in assessment.findings
        if f.status == "PASS"
        and f.category == "formatting_baseline"
        and isinstance(f.comparison_details, dict)
        and f.comparison_details.get("selection_mode") in ("IEEE_DEFAULT", "IEEE_PROVISIONAL")
    )
    intrinsic_warnings = sum(
        1
        for f in assessment.findings
        if f.status == "WARNING" and f.category == "intrinsic_manuscript_quality"
    )
    readiness_dict = (
        {
            "overall_category": readiness.overall_category,
            "total_applicable": readiness.total_applicable,
            "pass_count": readiness.pass_count,
            "issue_count": readiness.issue_count,
            "warning_count": readiness.warning_count,
            "unknown_count": readiness.unknown_count,
            "not_applicable_count": readiness.not_applicable_count,
            "critical_issues": readiness.critical_issues or [],
            "unresolved_requirements": readiness.unresolved_requirements or [],
            "limitations": readiness.limitations or [],
            "explanation": readiness.explanation,
            "rule_version": readiness.rule_version,
            "breakdown": {
                "confirmed_issues": readiness.issue_count,
                "conference_warnings": max(0, readiness.warning_count - intrinsic_warnings),
                "intrinsic_warnings": intrinsic_warnings,
                "advisory_warnings": advisory_warnings,
                "advisory_passes": advisory_passes,
                "primary_passes": max(0, readiness.pass_count - advisory_passes),
                "unknown_checks": readiness.unknown_count,
                "not_applicable": readiness.not_applicable_count,
                "total_detailed_warnings": readiness.warning_count + advisory_warnings,
            },
        }
        if readiness
        else None
    )

    # Extract formatting standard metadata from persisted formatting_baseline findings
    formatting_standard_info: dict[str, Any] | None = None
    for f in assessment.findings:
        if f.category == "formatting_baseline" and isinstance(f.comparison_details, dict):
            formatting_standard_info = {
                "formatting_standard": f.comparison_details.get("formatting_standard"),
                "selection_mode": f.comparison_details.get("selection_mode"),
                "is_provisional": f.comparison_details.get("is_provisional"),
            }
            break

    doc_analysis = getattr(assessment, "document_analysis", None)
    refs_result = (getattr(doc_analysis, "references_result", None) or {}) if doc_analysis else {}
    ref_verification_summary = refs_result.get("verification_summary")
    ref_verifications = refs_result.get("references") or []

    return {
        "assessment_metadata": {
            "assessment_id": str(assessment.id),
            "status": assessment.status,
            "rule_version": assessment.rule_version,
            "started_at": assessment.started_at.isoformat() if assessment.started_at else None,
            "completed_at": assessment.completed_at.isoformat() if assessment.completed_at else None,
            "requirement_snapshot_count": assessment.requirement_snapshot_count,
            "disclaimer": "This report reflects deterministic evaluation of available data and is not an official conference certification or acceptance guarantee.",
        },
        "document": {
            "id": str(document.id),
            "original_filename": document.original_filename,
            "file_extension": document.file_extension,
            "file_size": document.file_size,
        },
        "conference": {
            "id": str(conference.id),
            "name": conference.name,
            "acronym": conference.acronym,
            "edition_id": str(edition.id),
            "year": edition.year,
            "edition_label": edition.edition_label,
        },
        "requirement_snapshots": assessment.requirement_snapshots or [],
        "formatting_standard": formatting_standard_info,
        "findings_by_category": findings_by_category,
        "recommendations_by_priority": recommendations_by_priority,
        "readiness": readiness_dict,
        "reference_verification_summary": ref_verification_summary,
        "reference_verifications": ref_verifications,
        "unknown_and_unevaluable": unknown_or_unevaluable,
        "evidence_references": evidence_references,
        "limitations": (readiness.limitations or []) if readiness else [],
    }


def _index_findings(findings: list[Any]) -> dict[tuple[str, str, str, int], Any]:
    """Index findings deterministically with an occurrence ordinal to avoid collisions."""
    counts: dict[tuple[str, str, str], int] = {}
    indexed: dict[tuple[str, str, str, int], Any] = {}
    sorted_findings = sorted(
        findings,
        key=lambda f: (
            f.rule_id,
            f.category,
            f.requirement_key,
            f.status,
            f.explanation or "",
            str(f.conference_requirement_id or ""),
            str(f.id),
        ),
    )
    for f in sorted_findings:
        base_key = (f.rule_id, f.category, f.requirement_key)
        idx = counts.get(base_key, 0)
        counts[base_key] = idx + 1
        indexed[(*base_key, idx)] = f
    return indexed


def _index_snapshots(
    snapshots: list[dict[str, Any]],
) -> dict[tuple[str | None, str | None, int], str | None]:
    """Index requirement snapshots with an occurrence ordinal to preserve conflicting entries."""
    counts: dict[tuple[str | None, str | None], int] = {}
    indexed: dict[tuple[str | None, str | None, int], str | None] = {}
    sorted_snaps = sorted(
        snapshots,
        key=lambda s: (
            s.get("category") or "",
            s.get("requirement_key") or "",
            s.get("value_fingerprint") or "",
            s.get("raw_text") or "",
        ),
    )
    for s in sorted_snaps:
        base_key = (s.get("category"), s.get("requirement_key"))
        idx = counts.get(base_key, 0)
        counts[base_key] = idx + 1
        indexed[(*base_key, idx)] = s.get("value_fingerprint")
    return indexed


def compare_assessments(baseline: Any, target: Any) -> dict[str, Any]:
    """Compare two historical ComplianceAssessment snapshots without re-evaluating old runs."""
    base_findings = _index_findings(list(baseline.findings))
    targ_findings = _index_findings(list(target.findings))

    new_findings = [
        {"rule_id": k[0], "category": k[1], "requirement_key": k[2], "status": f.status}
        for k, f in targ_findings.items()
        if k not in base_findings
    ]
    resolved_findings = [
        {"rule_id": k[0], "category": k[1], "requirement_key": k[2], "previous_status": f.status}
        for k, f in base_findings.items()
        if k not in targ_findings
    ]
    changed_statuses = [
        {
            "rule_id": k[0],
            "category": k[1],
            "requirement_key": k[2],
            "baseline_status": base_findings[k].status,
            "target_status": targ_findings[k].status,
        }
        for k in base_findings
        if k in targ_findings and base_findings[k].status != targ_findings[k].status
    ]

    base_recs = {(r.rule_id, r.affected_area, r.suggested_action) for r in baseline.recommendations}
    targ_recs = {(r.rule_id, r.affected_area, r.suggested_action) for r in target.recommendations}

    base_snaps = _index_snapshots(list(baseline.requirement_snapshots or []))
    targ_snaps = _index_snapshots(list(target.requirement_snapshots or []))
    changed_snapshots = [
        {
            "category": k[0],
            "requirement_key": k[1],
            "baseline_fingerprint": base_snaps.get(k),
            "target_fingerprint": targ_snaps.get(k),
        }
        for k in set(base_snaps) | set(targ_snaps)
        if base_snaps.get(k) != targ_snaps.get(k)
    ]

    base_cat = baseline.readiness.overall_category if baseline.readiness else None
    targ_cat = target.readiness.overall_category if target.readiness else None

    return {
        "baseline_assessment_id": str(baseline.id),
        "target_assessment_id": str(target.id),
        "readiness_change": {
            "baseline_category": base_cat,
            "target_category": targ_cat,
            "changed": base_cat != targ_cat,
        },
        "new_findings": new_findings,
        "resolved_findings": resolved_findings,
        "changed_statuses": changed_statuses,
        "added_recommendations": [
            {"rule_id": r[0], "affected_area": r[1], "suggested_action": r[2]}
            for r in sorted(targ_recs - base_recs)
        ],
        "removed_recommendations": [
            {"rule_id": r[0], "affected_area": r[1], "suggested_action": r[2]}
            for r in sorted(base_recs - targ_recs)
        ],
        "changed_requirement_snapshots": changed_snapshots,
    }
