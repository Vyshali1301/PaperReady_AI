"""Manuscript-to-conference deterministic compliance engine (Phase 5)."""

from app.modules.compliance.engine import run_compliance_evaluation
from app.modules.compliance.matcher import extract_paper_properties
from app.modules.compliance.normalizer import NormalizedRequirement, normalize_conference_requirement
from app.modules.compliance.readiness import evaluate_readiness
from app.modules.compliance.report_builder import build_compliance_report, compare_assessments
from app.modules.compliance.rules import COMPLIANCE_RULE_VERSION

__all__ = [
    "COMPLIANCE_RULE_VERSION",
    "NormalizedRequirement",
    "build_compliance_report",
    "compare_assessments",
    "evaluate_readiness",
    "extract_paper_properties",
    "normalize_conference_requirement",
    "run_compliance_evaluation",
]
