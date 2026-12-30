from typing import Any

from app.modules.compliance.matcher import extract_paper_properties
from app.modules.compliance.normalizer import normalize_conference_requirement
from app.modules.compliance.readiness import evaluate_readiness
from app.modules.compliance.rules import (
    COMPLIANCE_RULE_VERSION,
    build_intrinsic_paper_findings,
    evaluate_normalized_requirement,
)
from app.modules.conference.standard_selector import select_formatting_standard
from app.modules.formatting import evaluate_formatting_against_standard
from app.modules.recommendations import generate_recommendations


def run_compliance_evaluation(
    *,
    document: Any,
    document_analysis: Any,
    conference_requirements: list[Any],
    latest_extraction_run: Any | None = None,
    rule_version: str = COMPLIANCE_RULE_VERSION,
) -> dict[str, Any]:
    """
    Execute the deterministic Phase 5 compliance, recommendation, and readiness pipeline.

    Returns snapshots, findings, recommendations, formatting_standard, and readiness dictionary.
    """
    paper_props = extract_paper_properties(document, document_analysis)
    normalized_reqs = [normalize_conference_requirement(req) for req in conference_requirements]
    standard_decision = select_formatting_standard(
        latest_run=latest_extraction_run,
        requirements=conference_requirements,
    )

    has_explicit_anon = any(
        nr.requirement_key == "anonymization_instruction" and nr.verification_status == "VERIFIED"
        for nr in normalized_reqs
    )

    requirement_snapshots: list[dict[str, Any]] = []
    for raw_req, norm_req in zip(conference_requirements, normalized_reqs):
        requirement_snapshots.append(
            {
                "conference_requirement_id": norm_req.conference_requirement_id,
                "category": norm_req.category,
                "requirement_key": norm_req.requirement_key,
                "raw_text": norm_req.raw_text,
                "normalized_value": norm_req.expected_value,
                "value_fingerprint": getattr(raw_req, "value_fingerprint", None),
                "unit": norm_req.unit,
                "conditions": norm_req.conditions,
                "verification_status": norm_req.verification_status,
                "evaluable": norm_req.evaluable,
                "evidence_refs": norm_req.evidence_refs,
            }
        )

    findings: list[dict[str, Any]] = [
        evaluate_normalized_requirement(
            nr,
            paper_props,
            has_explicit_anonymization_instruction=has_explicit_anon,
            rule_version=rule_version,
        )
        for nr in normalized_reqs
    ]
    findings.extend(build_intrinsic_paper_findings(paper_props, rule_version=rule_version))
    findings.extend(
        evaluate_formatting_against_standard(
            paper_props,
            standard_decision,
            rule_version=rule_version,
        )
    )

    recommendations = generate_recommendations(findings, rule_version=rule_version)
    readiness = evaluate_readiness(findings, rule_version=rule_version)

    return {
        "rule_version": rule_version,
        "formatting_standard": standard_decision.to_dict(),
        "requirement_snapshots": requirement_snapshots,
        "findings": findings,
        "recommendations": recommendations,
        "readiness": readiness,
    }
