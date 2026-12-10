from typing import Any

from app.modules.compliance.rules import COMPLIANCE_RULE_VERSION


def evaluate_readiness(
    findings: list[dict[str, Any]],
    *,
    rule_version: str = COMPLIANCE_RULE_VERSION,
) -> dict[str, Any]:
    """
    Compute a transparent categorical publication-readiness assessment.

    Categories: NOT_READY, NEEDS_REVIEW, READY_WITH_LIMITATIONS, READY.
    Never converts UNKNOWN to PASS and never invents numeric scores or percentages.
    """
    pass_count = sum(1 for f in findings if f["status"] == "PASS")
    issue_count = sum(1 for f in findings if f["status"] == "ISSUE")
    warning_count = sum(1 for f in findings if f["status"] == "WARNING")
    unknown_count = sum(1 for f in findings if f["status"] == "UNKNOWN")
    not_applicable_count = sum(1 for f in findings if f["status"] == "NOT_APPLICABLE")
    total_applicable = pass_count + issue_count + warning_count + unknown_count

    critical_issues = [
        f"{f['requirement_key']}: {f['explanation']}"
        for f in findings
        if f["status"] == "ISSUE"
    ]
    unresolved_requirements = [
        f"{f['requirement_key']} ({f['status']})"
        for f in findings
        if f["status"] in ("WARNING", "UNKNOWN")
    ]
    limitations = sorted(
        {
            f["limitation"]
            for f in findings
            if f.get("limitation")
        }
    )

    if issue_count > 0:
        category = "NOT_READY"
        explanation = (
            f"Not ready: {issue_count} confirmed compliance or manuscript issue(s) must be resolved."
        )
    elif warning_count > 0:
        category = "NEEDS_REVIEW"
        explanation = (
            f"Needs review: no confirmed issues, but {warning_count} warning(s) require manual verification."
        )
    elif unknown_count > 0 or total_applicable == 0:
        category = "READY_WITH_LIMITATIONS"
        explanation = (
            f"Ready with limitations: {pass_count} evaluated check(s) passed and 0 issues/warnings were found, "
            f"but {unknown_count} requirement(s) could not be evaluated due to missing data or unimplemented formatting checks."
        )
    else:
        category = "READY"
        explanation = (
            f"Ready: all {pass_count} applicable evaluated requirement(s) passed with supporting evidence and no unresolved limitations."
        )

    return {
        "overall_category": category,
        "total_applicable": total_applicable,
        "pass_count": pass_count,
        "issue_count": issue_count,
        "warning_count": warning_count,
        "unknown_count": unknown_count,
        "not_applicable_count": not_applicable_count,
        "critical_issues": critical_issues,
        "unresolved_requirements": unresolved_requirements,
        "limitations": limitations,
        "explanation": explanation,
        "rule_version": rule_version,
    }
