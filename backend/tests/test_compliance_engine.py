from types import SimpleNamespace
import uuid

from app.modules.compliance import (
    compare_assessments,
    evaluate_readiness,
    normalize_conference_requirement,
    run_compliance_evaluation,
)


def _req(
    *,
    category: str,
    key: str,
    raw_text: str,
    norm: dict | None,
    status: str = "VERIFIED",
    fp: str = "fp1",
):
    return SimpleNamespace(
        id=uuid.uuid4(),
        category=category,
        requirement_key=key,
        raw_text=raw_text,
        normalized_value=norm,
        value_fingerprint=fp,
        unit=None,
        conditions=None,
        verification_status=status,
        evidence_items=[
            SimpleNamespace(
                id=uuid.uuid4(),
                source_url="https://conf.example.org/cfp",
                source_page_title="CFP",
                supporting_excerpt=raw_text,
            )
        ],
    )


def _doc(*, ext: str = ".docx", author: str | None = None, mod_by: str | None = None):
    return SimpleNamespace(
        id=uuid.uuid4(),
        original_filename=f"paper{ext}",
        file_extension=ext,
        file_size=1024,
        document_metadata={"author": author, "last_modified_by": mod_by},
    )


def _analysis(*, abstract_words: int | None = 120, findings: list | None = None):
    secs = []
    if abstract_words is not None:
        secs.append(
            {
                "canonical_type": "abstract",
                "heading_text": "Abstract",
                "word_count": abstract_words,
            }
        )
    return SimpleNamespace(
        id=uuid.uuid4(),
        section_result={"section_analyses": secs},
        structure_result={"expected_sections_status": {"abstract": "detected" if abstract_words is not None else "potentially_missing"}},
        cross_reference_result={"summary": {}, "unreferenced_figures": [], "unreferenced_tables": []},
        citations_result={"unmatched_citations_count": 0},
        references_result={"unused_references_count": 0},
        findings=findings or [],
    )


def test_normalization_preserves_unsupported_and_ambiguous_requirements() -> None:
    tmpl_req = _req(
        category="formatting",
        key="template_or_style",
        raw_text="Use the official conference LaTeX/Word template.",
        norm={"templates": ["IEEE"]},
        status="VERIFIED",
    )
    nr = normalize_conference_requirement(tmpl_req)
    assert nr.evaluable is False
    assert "visual inspection" in (nr.unsupported_reason or "").lower()

    uncertain_abs = _req(
        category="formatting",
        key="abstract_word_limit",
        raw_text="Abstract around 250 words.",
        norm={"max_words": 250},
        status="UNCERTAIN",
    )
    nr_unc = normalize_conference_requirement(uncertain_abs)
    assert nr_unc.evaluable is False


def test_compliance_rules_all_five_statuses_and_recommendations() -> None:
    reqs = [
        _req(
            category="formatting",
            key="abstract_word_limit",
            raw_text="Abstract max 150 words.",
            norm={"max_words": 150},
        ),
        _req(
            category="formatting",
            key="accepted_file_formats",
            raw_text="Submit in PDF only.",
            norm={"formats": ["PDF"]},
        ),
        _req(
            category="submission",
            key="review_anonymity_policy",
            raw_text="Double-blind review; remove author names.",
            norm={"policy": "double-blind"},
        ),
        _req(
            category="submission",
            key="anonymization_instruction",
            raw_text="Remove author metadata.",
            norm={"anonymization_mentioned": True},
        ),
        _req(
            category="formatting",
            key="max_page_count",
            raw_text="Max 8 pages.",
            norm={"max_pages": 8},
        ),
        _req(
            category="deadline",
            key="paper_submission_deadline",
            raw_text="Deadline: Dec 30, 2026.",
            norm={"date": "2026-12-30"},
        ),
        _req(
            category="formatting",
            key="font_size",
            raw_text="Conflicting font sizes.",
            norm={"font_size": 10.0},
            status="CONFLICTING",
        ),
    ]

    # Abstract 180 > 150 (ISSUE), .docx vs PDF (ISSUE), author exposed (ISSUE),
    # max_page_count (UNKNOWN), future deadline (NOT_APPLICABLE), conflicting font (WARNING)
    out = run_compliance_evaluation(
        document=_doc(ext=".docx", author="Alice"),
        document_analysis=_analysis(abstract_words=180),
        conference_requirements=reqs,
    )
    statuses = {f["requirement_key"]: f["status"] for f in out["findings"]}
    assert statuses["abstract_word_limit"] == "ISSUE"
    assert statuses["accepted_file_formats"] == "ISSUE"
    assert statuses["review_anonymity_policy"] == "ISSUE"
    assert statuses["anonymization_instruction"] == "ISSUE"
    assert statuses["max_page_count"] == "UNKNOWN"
    assert statuses["paper_submission_deadline"] == "NOT_APPLICABLE"
    assert statuses["font_size"] == "WARNING"

    assert out["readiness"]["overall_category"] == "NOT_READY"
    assert out["readiness"]["issue_count"] == 4
    assert out["readiness"]["unknown_count"] == 1
    assert out["readiness"]["warning_count"] == 1
    assert out["readiness"]["not_applicable_count"] == 1
    assert any("at least 30 words" in r["suggested_action"] for r in out["recommendations"])


def test_missing_abstract_returns_unknown_not_pass_or_issue() -> None:
    reqs = [
        _req(
            category="formatting",
            key="abstract_word_limit",
            raw_text="Abstract max 150 words.",
            norm={"max_words": 150},
        )
    ]
    out = run_compliance_evaluation(
        document=_doc(),
        document_analysis=_analysis(abstract_words=None),
        conference_requirements=reqs,
    )
    assert out["findings"][0]["status"] == "UNKNOWN"
    assert out["readiness"]["overall_category"] == "READY_WITH_LIMITATIONS"


def test_readiness_categories_all_four_outcomes() -> None:
    assert evaluate_readiness([{"status": "PASS", "requirement_key": "a", "explanation": "ok"}])["overall_category"] == "READY"
    assert evaluate_readiness([{"status": "PASS", "requirement_key": "a", "explanation": "ok"}, {"status": "UNKNOWN", "requirement_key": "b", "explanation": "u"}])["overall_category"] == "READY_WITH_LIMITATIONS"
    assert evaluate_readiness([{"status": "WARNING", "requirement_key": "a", "explanation": "w"}])["overall_category"] == "NEEDS_REVIEW"
    assert evaluate_readiness([{"status": "ISSUE", "requirement_key": "a", "explanation": "i"}])["overall_category"] == "NOT_READY"


def test_review_anonymity_policy_alone_with_author_metadata_returns_warning() -> None:
    reqs = [
        _req(
            category="submission",
            key="review_anonymity_policy",
            raw_text="Double-blind review.",
            norm={"policy": "double-blind"},
        )
    ]
    out = run_compliance_evaluation(
        document=_doc(ext=".docx", author="Alice"),
        document_analysis=_analysis(abstract_words=120),
        conference_requirements=reqs,
    )
    assert len(out["findings"]) == 1
    assert out["findings"][0]["status"] == "WARNING"
    assert out["readiness"]["overall_category"] == "NEEDS_REVIEW"
    assert len(out["recommendations"]) == 1
    assert out["recommendations"][0]["priority"] == "medium"


def test_compare_assessments_is_collision_safe_for_conflicting_requirements() -> None:
    f_base = SimpleNamespace(
        id=uuid.uuid4(),
        conference_requirement_id=uuid.uuid4(),
        rule_id="RULE_CONFLICTING_REQUIREMENT",
        category="formatting",
        requirement_key="font_size",
        status="WARNING",
        explanation="Font size 10pt",
    )
    f_targ_1 = SimpleNamespace(
        id=uuid.uuid4(),
        conference_requirement_id=uuid.uuid4(),
        rule_id="RULE_CONFLICTING_REQUIREMENT",
        category="formatting",
        requirement_key="font_size",
        status="WARNING",
        explanation="Font size 10pt",
    )
    f_targ_2 = SimpleNamespace(
        id=uuid.uuid4(),
        conference_requirement_id=uuid.uuid4(),
        rule_id="RULE_CONFLICTING_REQUIREMENT",
        category="formatting",
        requirement_key="font_size",
        status="WARNING",
        explanation="Font size 11pt",
    )
    baseline = SimpleNamespace(
        id=uuid.uuid4(),
        findings=[f_base],
        recommendations=[],
        requirement_snapshots=[
            {"category": "formatting", "requirement_key": "font_size", "value_fingerprint": "fp_10", "raw_text": "10pt"}
        ],
        readiness=SimpleNamespace(overall_category="NEEDS_REVIEW"),
    )
    target = SimpleNamespace(
        id=uuid.uuid4(),
        findings=[f_targ_1, f_targ_2],
        recommendations=[],
        requirement_snapshots=[
            {"category": "formatting", "requirement_key": "font_size", "value_fingerprint": "fp_10", "raw_text": "10pt"},
            {"category": "formatting", "requirement_key": "font_size", "value_fingerprint": "fp_11", "raw_text": "11pt"},
        ],
        readiness=SimpleNamespace(overall_category="NEEDS_REVIEW"),
    )
    diff = compare_assessments(baseline, target)
    assert len(diff["new_findings"]) == 1
    assert diff["new_findings"][0]["requirement_key"] == "font_size"
    assert len(diff["changed_requirement_snapshots"]) == 1
    assert diff["changed_requirement_snapshots"][0]["target_fingerprint"] == "fp_11"
