"""
Reproducible offline evaluation harness for PaperReady AI (Phase 7).

Evaluates controlled DOCX and PDF manuscripts plus conference CFP HTML fixtures
against human-authored ground-truth expectations without fabricating metrics.
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import io
import json
from typing import Any

from docx import Document
from PIL import Image
import pymupdf

from app.models.annotation import AnnotationStatus
from app.modules.annotations import (
    AnnotationInput,
    generate_annotated_docx,
    generate_annotated_pdf,
    match_finding_to_document,
)
from app.modules.citations import analyze_citations_and_references
from app.modules.conference.deadline_extractor import extract_deadlines_from_page
from app.modules.conference.formatting_extractor import extract_formatting_from_page
from app.modules.conference.html_parser import parse_conference_html
from app.modules.conference.submission_extractor import extract_submission_requirements_from_page
from app.modules.document.extractor import extract_docx_content
from app.modules.document.pdf_extractor import extract_pdf_content
from app.modules.figures_tables import analyze_figures_tables_and_crossrefs
from app.modules.structure import analyze_structure_and_sections
from app.services.anchor_service import _extract_finding_excerpt_and_hints


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    fmt: str  # "docx" | "pdf"
    raw_bytes: bytes
    expected_finding_ids: set[str]
    expected_annotatable_finding_ids: set[str]
    expected_skipped_finding_ids: set[str]
    expected_min_pages_or_paras: int


def _prf1(tp: int, fp: int, fn: int) -> dict[str, Any]:
    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = (
        round(2 * precision * recall / (precision + recall), 4)
        if precision is not None and recall is not None and (precision + recall) > 0
        else None
    )
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


def _make_docx_clean() -> bytes:
    d = Document()
    d.core_properties.title = "Clean Eval Paper"
    d.core_properties.author = "Eval Author"
    for heading, body in [
        ("Abstract", "We study reproducible manuscript verification across academic conferences."),
        ("1. Introduction", "Figure 1 summarizes the workflow and citation [1] gives background."),
        ("2. Methodology", "Our deterministic parser checks sections, figures, and citations."),
        ("3. Results", "Figure 1: End-to-end verification pipeline."),
        ("4. Conclusion", "All findings remain traceable to manuscript evidence."),
        ("References", "[1] Eval Author (2025). Verification Systems. Conf."),
    ]:
        d.add_heading(heading, level=1)
        d.add_paragraph(body)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _make_docx_issues() -> bytes:
    d = Document()
    d.core_properties.title = "Issues Eval DOCX"
    d.core_properties.author = "Eval Author"
    d.add_heading("Abstract", level=1)
    d.add_paragraph("Concise abstract.")
    d.add_heading("1. Introduction", level=1)
    d.add_paragraph("See Figure 7 for missing target and citation [99] alongside [1].")
    d.add_heading("2. Methodology", level=1)
    d.add_paragraph("Method description without conclusion section.")
    d.add_heading("References", level=1)
    d.add_paragraph("[1] Baseline Author (2025). Study. Conf.")
    d.add_paragraph("[2] Unused Author (2024). Uncited Paper. Conf.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _make_docx_ambiguous() -> bytes:
    d = Document()
    d.core_properties.title = "Ambiguous Eval DOCX"
    d.add_heading("Abstract", level=1)
    d.add_paragraph("Repeated phrase alpha. Repeated phrase alpha.")
    d.add_heading("1. Introduction", level=1)
    d.add_paragraph("See Table 3 for missing target.")
    d.add_heading("References", level=1)
    d.add_paragraph("[1] Author (2025). Title. Conf.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _make_pdf_clean() -> bytes:
    pdf = pymupdf.open()
    p1 = pdf.new_page(width=595, height=842)
    p1.insert_text((72, 72), "Abstract")
    p1.insert_text((72, 100), "Clean PDF manuscript for evaluation.")
    p1.insert_text((72, 140), "1. Introduction")
    p1.insert_text((72, 168), "Background citation [1] is verified locally.")
    p1.insert_text((72, 200), "2. Methodology")
    p1.insert_text((72, 228), "Deterministic layout extraction.")
    p1.insert_text((72, 260), "3. Results")
    p1.insert_text((72, 288), "Consistent results reported.")
    p1.insert_text((72, 320), "4. Conclusion")
    p1.insert_text((72, 348), "Summary of findings.")
    p1.insert_text((72, 380), "References")
    p1.insert_text((72, 408), "[1] Author (2025). Title. Conf.")
    raw = pdf.tobytes()
    pdf.close()
    return raw


def _make_pdf_issues_and_scanned() -> bytes:
    pdf = pymupdf.open()
    p1 = pdf.new_page(width=595, height=842)
    p1.insert_text((72, 72), "Abstract")
    p1.insert_text((72, 100), "PDF manuscript with missing figure and citation.")
    p1.insert_text((72, 140), "1. Introduction")
    p1.insert_text((72, 168), "See Figure 9 and citation [77] for details.")
    p1.insert_text((72, 200), "References")
    p1.insert_text((72, 228), "[1] Author (2025). Title. Conf.")

    p2 = pdf.new_page(width=595, height=842)
    img = Image.new("RGB", (200, 200), color=(220, 220, 220))
    ibuf = io.BytesIO()
    img.save(ibuf, format="PNG")
    p2.insert_image(pymupdf.Rect(50, 50, 300, 300), stream=ibuf.getvalue())

    raw = pdf.tobytes()
    pdf.close()
    return raw


def _make_pdf_rotated_multipage() -> bytes:
    pdf = pymupdf.open()
    p1 = pdf.new_page(width=612, height=792)
    p1.insert_text((72, 72), "Abstract")
    p1.insert_text((72, 100), "Letter-sized first page.")
    p2 = pdf.new_page(width=595, height=842)
    p2.insert_text((72, 72), "1. Introduction")
    p2.insert_text((72, 100), "See Figure 12 on rotated page.")
    p2.set_rotation(90)
    p3 = pdf.new_page(width=595, height=842)
    p3.insert_text((72, 72), "References")
    p3.insert_text((72, 100), "[1] Author (2025). Title. Conf.")
    raw = pdf.tobytes()
    pdf.close()
    return raw


def build_evaluation_cases() -> list[EvalCase]:
    return [
        EvalCase(
            case_id="docx_clean_standard",
            fmt="docx",
            raw_bytes=_make_docx_clean(),
            expected_finding_ids={"struct-core-sections-present", "xref-all-matched", "cite-all-matched"},
            expected_annotatable_finding_ids=set(),
            expected_skipped_finding_ids={"struct-core-sections-present", "xref-all-matched", "cite-all-matched"},
            expected_min_pages_or_paras=12,
        ),
        EvalCase(
            case_id="docx_broken_xref_and_citations",
            fmt="docx",
            raw_bytes=_make_docx_issues(),
            expected_finding_ids={
                "struct-missing-core-sections",
                "xref-missing-targets",
                "cite-unmatched-in-text",
                "ref-unused-entries",
            },
            expected_annotatable_finding_ids={"xref-missing-targets", "cite-unmatched-in-text", "ref-unused-entries"},
            expected_skipped_finding_ids={"struct-missing-core-sections"},
            expected_min_pages_or_paras=8,
        ),
        EvalCase(
            case_id="docx_ambiguous_missing_table",
            fmt="docx",
            raw_bytes=_make_docx_ambiguous(),
            expected_finding_ids={"struct-missing-core-sections", "xref-missing-targets"},
            expected_annotatable_finding_ids={"xref-missing-targets"},
            expected_skipped_finding_ids={"struct-missing-core-sections"},
            expected_min_pages_or_paras=6,
        ),
        EvalCase(
            case_id="pdf_clean_standard",
            fmt="pdf",
            raw_bytes=_make_pdf_clean(),
            expected_finding_ids={"struct-core-sections-present", "cite-all-matched"},
            expected_annotatable_finding_ids=set(),
            expected_skipped_finding_ids={"struct-core-sections-present", "cite-all-matched"},
            expected_min_pages_or_paras=1,
        ),
        EvalCase(
            case_id="pdf_issues_and_scanned_page",
            fmt="pdf",
            raw_bytes=_make_pdf_issues_and_scanned(),
            expected_finding_ids={
                "struct-missing-core-sections",
                "xref-missing-targets",
                "cite-unmatched-in-text",
                "ref-unused-entries",
            },
            expected_annotatable_finding_ids={"xref-missing-targets", "cite-unmatched-in-text"},
            expected_skipped_finding_ids={"struct-missing-core-sections"},
            expected_min_pages_or_paras=2,
        ),
        EvalCase(
            case_id="pdf_rotated_letter_multipage",
            fmt="pdf",
            raw_bytes=_make_pdf_rotated_multipage(),
            expected_finding_ids={"struct-missing-core-sections", "xref-missing-targets"},
            expected_annotatable_finding_ids={"xref-missing-targets"},
            expected_skipped_finding_ids={"struct-missing-core-sections"},
            expected_min_pages_or_paras=3,
        ),
    ]


def evaluate_conference_fixtures() -> dict[str, Any]:
    """Evaluate conference HTML parser, deadline/timezone uncertainty, and formatting extractors."""
    ref_time = datetime(2027, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
    html_clear = """
    <html><head><title>EvalConf 2027</title></head><body>
      <p>Paper submission deadline: May 15, 2027 at 23:59 UTC</p>
      <p>Abstract must be at most 200 words.</p>
      <p>Papers may be up to 8 pages in PDF format.</p>
      <p>Submissions must be double-blind anonymized.</p>
    </body></html>
    """
    html_ambiguous = """
    <html><head><title>AmbigConf</title></head><body>
      <div id="root"></div>
      <script>window.__APP__ = {};</script>
      <p>Camera-ready deadline: June 1, 2027 at 18:00 IST</p>
    </body></html>
    """
    parsed_clear = parse_conference_html(url="https://example.org/cfp", html=html_clear)
    parsed_ambig = parse_conference_html(url="https://example.org/ambig", html=html_ambiguous)

    deadlines_clear = extract_deadlines_from_page(
        parsed_clear, reference_timestamp=ref_time, retrieved_at=ref_time
    )
    deadlines_ambig = extract_deadlines_from_page(
        parsed_ambig, reference_timestamp=ref_time, retrieved_at=ref_time
    )
    fmt_clear = extract_formatting_from_page(parsed_clear, retrieved_at=ref_time)
    sub_clear = extract_submission_requirements_from_page(parsed_clear, retrieved_at=ref_time)

    checks = {
        "clear_deadline_extracted": len(deadlines_clear) >= 1,
        "ambiguous_ist_marked_uncertain": any(
            d.get("verification_status") == "UNCERTAIN" for d in deadlines_ambig
        ),
        "spa_flagged_when_root_empty": parsed_ambig.is_likely_js_rendered,
        "abstract_word_limit_extracted": any(
            r.get("requirement_key") == "abstract_word_limit" for r in fmt_clear
        ),
        "page_limit_extracted": any(
            r.get("requirement_key") == "page_limit" for r in fmt_clear
        ),
        "anonymity_extracted": any(
            r.get("requirement_key") == "review_anonymity_policy" for r in sub_clear
        ),
    }
    passed = sum(1 for v in checks.values() if v)
    return {
        "fixtures_evaluated": 2,
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
    }


def run_full_evaluation() -> dict[str, Any]:
    cases = build_evaluation_cases()
    case_reports: list[dict[str, Any]] = []

    counts = {
        "structure": {"tp": 0, "fp": 0, "fn": 0},
        "cross_references": {"tp": 0, "fp": 0, "fn": 0},
        "citations": {"tp": 0, "fp": 0, "fn": 0},
    }
    anchor_correct = 0
    anchor_total = 0
    placement_applied_expected = 0
    placement_expected_total = 0
    report_only_preserved = 0
    report_only_total = 0
    scanned_page_protected = False

    for case in cases:
        if case.fmt == "docx":
            ext_res = extract_docx_content(
                raw_bytes=case.raw_bytes,
                original_filename=f"{case.case_id}.docx",
                file_size=len(case.raw_bytes),
            )
            extraction_ok = len(ext_res.content.get("paragraphs", [])) >= case.expected_min_pages_or_paras
        else:
            ext_res = extract_pdf_content(
                raw_bytes=case.raw_bytes,
                original_filename=f"{case.case_id}.pdf",
                file_size=len(case.raw_bytes),
            )
            extraction_ok = len(ext_res.content.get("pages", [])) >= case.expected_min_pages_or_paras
            if case.case_id == "pdf_issues_and_scanned_page":
                scanned_page_protected = 2 in (ext_res.content.get("scanned_detection") or {}).get("scanned_pages", [])

        s_res, _, s_findings = analyze_structure_and_sections(ext_res.content)
        _, _, f_findings = analyze_figures_tables_and_crossrefs(
            ext_res.content,
            raw_docx_bytes=case.raw_bytes if case.fmt == "docx" else None,
        )
        _, _, c_findings = analyze_citations_and_references(
            ext_res.content,
            structure_result=s_res,
            verify_external=False,
        )
        all_findings = [*s_findings, *f_findings, *c_findings]
        found_ids = {f["finding_id"] for f in all_findings}

        # Per-module TP/FP/FN on tracked finding IDs
        module_prefixes = {
            "structure": ("struct-",),
            "cross_references": ("xref-",),
            "citations": ("cite-", "ref-"),
        }
        for mod_key, prefixes in module_prefixes.items():
            pred = {fid for fid in found_ids if fid.startswith(prefixes)}
            exp = {fid for fid in case.expected_finding_ids if fid.startswith(prefixes)}
            counts[mod_key]["tp"] += len(pred & exp)
            counts[mod_key]["fp"] += len(pred - exp)
            counts[mod_key]["fn"] += len(exp - pred)

        # Anchoring & Annotation Placement evaluation
        ann_inputs: list[AnnotationInput] = []
        for f in all_findings:
            fid = f["finding_id"]
            excerpt, sec_hint, p_hint, is_rep = _extract_finding_excerpt_and_hints(f)
            cand = match_finding_to_document(
                ext_res.content,
                finding_id=fid,
                analysis_module=f["module_name"],
                issue_category=f["status"],
                severity=f["severity"],
                excerpt=None if is_rep else excerpt,
                source_format=case.fmt,
                section_hint=sec_hint,
                paragraph_index_hint=p_hint,
            )
            if fid in case.expected_annotatable_finding_ids:
                anchor_total += 1
                if cand.matching_method in ("EXACT", "FUZZY"):
                    anchor_correct += 1
            ann_inputs.append(
                AnnotationInput(
                    anchor_id=None,
                    finding_id=fid,
                    analysis_module=f["module_name"],
                    title=f["short_description"],
                    explanation=f["detailed_explanation"],
                    evidence="; ".join(f.get("evidence") or []) or None,
                    suggested_action=f.get("suggested_action"),
                    severity=f["severity"],
                    finding_status=f["status"],
                    matching_method=cand.matching_method,
                    matching_confidence=cand.matching_confidence,
                    paragraph_index=cand.paragraph_index,
                    table_index=cand.table_index,
                    table_row_index=cand.table_row_index,
                    table_col_index=cand.table_col_index,
                    char_start=cand.char_start,
                    char_end=cand.char_end,
                    exact_excerpt=cand.exact_excerpt,
                    page_number=cand.page_number,
                    block_index=cand.block_index,
                    bbox=cand.bbox,
                )
            )

        if case.fmt == "docx":
            art_res = generate_annotated_docx(case.raw_bytes, ann_inputs)
        else:
            art_res = generate_annotated_pdf(
                case.raw_bytes,
                ann_inputs,
                extracted_content=ext_res.content,
            )

        outcomes_by_id = {o.finding_id: o for o in art_res.outcomes}
        for fid in case.expected_annotatable_finding_ids:
            placement_expected_total += 1
            if fid in outcomes_by_id and outcomes_by_id[fid].annotation_status == AnnotationStatus.APPLIED.value:
                placement_applied_expected += 1
        for fid in case.expected_skipped_finding_ids:
            report_only_total += 1
            if fid not in outcomes_by_id or outcomes_by_id[fid].annotation_status != AnnotationStatus.APPLIED.value:
                report_only_preserved += 1

        case_reports.append(
            {
                "case_id": case.case_id,
                "format": case.fmt,
                "extraction_complete": extraction_ok,
                "found_finding_ids": sorted(found_ids),
                "applied_annotations": art_res.applied_count,
                "skipped_annotations": art_res.skipped_count,
            }
        )

    return {
        "dataset_summary": {
            "total_manuscript_cases": len(cases),
            "docx_cases": sum(1 for c in cases if c.fmt == "docx"),
            "pdf_cases": sum(1 for c in cases if c.fmt == "pdf"),
            "ground_truth_origin": "Controlled synthetic DOCX/PDF test manuscripts authored for Phase 7 evaluation",
        },
        "module_metrics": {
            "structure": _prf1(**counts["structure"]),
            "cross_references": _prf1(**counts["cross_references"]),
            "citations": _prf1(**counts["citations"]),
            "ai_writing": {"status": "NOT_EVALUATED", "reason": "Stylistic risk indicators do not have binary AI-authorship ground truth."},
            "image_analysis": {"status": "UNSUPPORTED", "reason": "Module 6 image DPI/resolution inspection is not implemented."},
            "formatting": {"status": "PARTIAL", "reason": "Only abstract_word_limit and file_format are evaluated in Phase 5; layout/fonts are unsupported."},
        },
        "anchoring_and_annotation_metrics": {
            "anchor_match_accuracy": round(anchor_correct / anchor_total, 4) if anchor_total else None,
            "anchor_correct": anchor_correct,
            "anchor_total": anchor_total,
            "annotation_placement_accuracy": round(placement_applied_expected / placement_expected_total, 4) if placement_expected_total else None,
            "placement_applied_expected": placement_applied_expected,
            "placement_expected_total": placement_expected_total,
            "report_only_preservation_rate": round(report_only_preserved / report_only_total, 4) if report_only_total else None,
            "scanned_page_protected": scanned_page_protected,
        },
        "conference_evaluation": evaluate_conference_fixtures(),
        "cases": case_reports,
    }


if __name__ == "__main__":
    print(json.dumps(run_full_evaluation(), indent=2))
