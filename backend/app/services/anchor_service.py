import re
from typing import Any
import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.document_analysis import DocumentAnalysis
from app.models.location_anchor import DocumentLocationAnchor
from app.models.research_document import ResearchDocument
from app.modules.annotations import AnchorCandidate, match_finding_to_document
from app.services.document_service import get_document_by_id

# Findings that are intentionally global/summary/unsupported and must stay report-only
# rather than forcing an arbitrary text highlight.
REPORT_ONLY_PHASE3_FINDING_IDS: frozenset[str] = frozenset(
    {
        "struct-no-headings",
        "struct-missing-core-sections",
        "struct-core-sections-present",
        "xref-all-matched",
        "fig-unsupported-objects",
        "cite-all-matched",
        "ref-section-missing",
        "ref-section-empty",
        "ai-writing-no-indicators",
    }
)

_PARA_SUFFIX_RE = re.compile(r"\s*\(para\s+(\d+)\)\s*$", re.I)
_PARA_LOC_RE = re.compile(r"\bparagraph\s+(\d+)\b", re.I)
_DIAGNOSTIC_METRIC_RE = re.compile(r"^(?:analyzed_sentences|Mean length|variance)=", re.I)


def _extract_finding_excerpt_and_hints(
    finding: dict[str, Any],
) -> tuple[str | None, str | None, int | None, bool]:
    """
    Derive a clean candidate text excerpt, section hint, paragraph_index_hint,
    and report_only flag from a Phase 3 finding without fabricating locations.
    """
    finding_id = str(finding.get("finding_id") or "")
    module_name = str(finding.get("module_name") or "")
    location = finding.get("location")
    section_hint = location if isinstance(location, str) else None

    paragraph_hint: int | None = None
    if isinstance(location, str):
        m_loc = _PARA_LOC_RE.search(location)
        if m_loc:
            paragraph_hint = int(m_loc.group(1))

    if finding_id in REPORT_ONLY_PHASE3_FINDING_IDS or module_name == "image_analysis":
        return None, section_hint, paragraph_hint, True

    evidence = finding.get("evidence") or []
    excerpt: str | None = None
    for item in evidence:
        if not isinstance(item, str) or not item.strip():
            continue
        cleaned = item.strip()
        if _DIAGNOSTIC_METRIC_RE.match(cleaned):
            continue
        for prefix in ("Excerpt:", "Sentence:", "Heading:", "Callout:"):
            if cleaned.startswith(prefix):
                cleaned = cleaned[len(prefix) :].strip()
        m_para = _PARA_SUFFIX_RE.search(cleaned)
        if m_para:
            if paragraph_hint is None:
                paragraph_hint = int(m_para.group(1))
            cleaned = cleaned[: m_para.start()].strip()
        if cleaned:
            excerpt = cleaned
            break

    return excerpt, section_hint, paragraph_hint, False


def _build_anchor_row(
    *,
    document_id: uuid.UUID,
    document_analysis_id: uuid.UUID | None,
    compliance_assessment_id: uuid.UUID | None,
    cand: AnchorCandidate,
) -> DocumentLocationAnchor:
    return DocumentLocationAnchor(
        id=uuid.uuid4(),
        document_id=document_id,
        document_analysis_id=document_analysis_id,
        compliance_assessment_id=compliance_assessment_id,
        finding_id=cand.finding_id,
        analysis_module=cand.analysis_module,
        issue_category=cand.issue_category,
        severity=cand.severity,
        source_format=cand.source_format,
        section_name=cand.section_name,
        heading_text=cand.heading_text,
        paragraph_index=cand.paragraph_index,
        page_number=cand.page_number,
        block_index=cand.block_index,
        bbox=cand.bbox,
        table_index=cand.table_index,
        table_row_index=cand.table_row_index,
        table_col_index=cand.table_col_index,
        char_start=cand.char_start,
        char_end=cand.char_end,
        exact_excerpt=cand.exact_excerpt,
        context_before=cand.context_before,
        context_after=cand.context_after,
        matching_method=cand.matching_method,
        matching_confidence=cand.matching_confidence,
        explanation=cand.explanation,
    )


_MULTI_ANCHOR_FINDING_IDS: frozenset[str] = frozenset(
    {
        "fig-duplicate-numbering",
        "tbl-duplicate-numbering",
        "xref-unreferenced-figures",
        "xref-unreferenced-tables",
        "sec-empty-sections",
        "sec-short-sections",
    }
)


def _extract_all_finding_excerpts(finding: dict[str, Any]) -> list[str]:
    """Extract all clean text excerpts from a finding's evidence list for multi-target anchoring."""
    excerpts: list[str] = []
    for item in (finding.get("evidence") or []):
        if not isinstance(item, str) or not item.strip():
            continue
        cleaned = item.strip()
        if _DIAGNOSTIC_METRIC_RE.match(cleaned):
            continue
        for prefix in ("Excerpt:", "Sentence:", "Heading:", "Callout:"):
            if cleaned.startswith(prefix):
                cleaned = cleaned[len(prefix) :].strip()
        cleaned = _PARA_SUFFIX_RE.sub("", cleaned).strip()
        if cleaned and cleaned not in excerpts:
            excerpts.append(cleaned)
    return excerpts[:20]


def anchor_phase3_findings(
    db: Session,
    *,
    document: ResearchDocument,
    analysis: DocumentAnalysis,
    findings: list[dict[str, Any]],
) -> list[DocumentLocationAnchor]:
    """Persist DocumentLocationAnchor rows for Phase 3 findings on a document."""
    anchors: list[DocumentLocationAnchor] = []
    ext = (document.file_extension or ".docx").lstrip(".") or "docx"
    seen_keys: set[tuple[str, str]] = set()

    for f in findings:
        fid = str(f.get("finding_id") or "unknown-finding")
        mod = str(f.get("module_name") or "unknown")
        if (fid, mod) in seen_keys:
            continue
        seen_keys.add((fid, mod))

        excerpt, section_hint, paragraph_hint, is_report_only = _extract_finding_excerpt_and_hints(f)
        if not is_report_only and (fid in _MULTI_ANCHOR_FINDING_IDS or fid.startswith("struct-duplicate-")):
            multi_excerpts = _extract_all_finding_excerpts(f)
            if len(multi_excerpts) > 1:
                for ex_item in multi_excerpts:
                    cand = match_finding_to_document(
                        document.extracted_content,
                        finding_id=fid,
                        analysis_module=mod,
                        issue_category=f.get("status", "UNKNOWN"),
                        severity=f.get("severity", "info"),
                        excerpt=ex_item,
                        source_format=ext,
                        section_hint=section_hint,
                    )
                    row = _build_anchor_row(
                        document_id=document.id,
                        document_analysis_id=analysis.id,
                        compliance_assessment_id=None,
                        cand=cand,
                    )
                    db.add(row)
                    anchors.append(row)
                continue

        if is_report_only:
            cand = match_finding_to_document(
                document.extracted_content,
                finding_id=fid,
                analysis_module=mod,
                issue_category=f.get("status", "UNKNOWN"),
                severity=f.get("severity", "info"),
                excerpt=None,
                source_format=ext,
                section_hint=section_hint,
            )
        else:
            cand = match_finding_to_document(
                document.extracted_content,
                finding_id=fid,
                analysis_module=mod,
                issue_category=f.get("status", "UNKNOWN"),
                severity=f.get("severity", "info"),
                excerpt=excerpt,
                source_format=ext,
                section_hint=section_hint,
                paragraph_index_hint=paragraph_hint,
            )

        row = _build_anchor_row(
            document_id=document.id,
            document_analysis_id=analysis.id,
            compliance_assessment_id=None,
            cand=cand,
        )
        db.add(row)
        anchors.append(row)
    return anchors


def anchor_compliance_findings(
    db: Session,
    *,
    document: ResearchDocument,
    assessment_id: uuid.UUID,
    findings: list[Any],
) -> list[DocumentLocationAnchor]:
    """
    Persist DocumentLocationAnchor rows for Phase 5 ComplianceFinding records.
    Conference-level rules (deadlines, submission policies, global formatting) remain
    report-only; only manuscript-specific findings with real excerpts are span-anchored.
    """
    anchors: list[DocumentLocationAnchor] = []
    ext = (document.file_extension or ".docx").lstrip(".") or "docx"

    for f in findings:
        section_hint: str | None = None
        excerpt: str | None = None
        paragraph_hint: int | None = None

        if f.requirement_key == "abstract_word_limit":
            section_hint = "Abstract"
        elif f.category == "intrinsic_manuscript_quality" and isinstance(f.actual_value, dict):
            ev_list = f.actual_value.get("evidence") or []
            loc = f.actual_value.get("location")
            fake_finding = {
                "finding_id": f.requirement_key,
                "module_name": (f.comparison_details or {}).get("source_module", f.category),
                "evidence": ev_list,
                "location": loc,
            }
            excerpt, section_hint, paragraph_hint, is_report_only = _extract_finding_excerpt_and_hints(
                fake_finding
            )
            if is_report_only:
                excerpt = None

        cand = match_finding_to_document(
            document.extracted_content,
            finding_id=str(f.id),
            analysis_module=f.category,
            issue_category=f.requirement_key,
            severity=f.severity,
            excerpt=excerpt,
            source_format=ext,
            section_hint=section_hint,
            paragraph_index_hint=paragraph_hint,
        )
        row = _build_anchor_row(
            document_id=document.id,
            document_analysis_id=None,
            compliance_assessment_id=assessment_id,
            cand=cand,
        )
        db.add(row)
        anchors.append(row)
    return anchors


def list_document_anchors(
    db: Session,
    *,
    document_id: uuid.UUID,
    matching_method: str | None = None,
    analysis_module: str | None = None,
    analysis_id: uuid.UUID | None = None,
) -> list[DocumentLocationAnchor]:
    get_document_by_id(db, document_id)
    stmt = select(DocumentLocationAnchor).where(DocumentLocationAnchor.document_id == document_id)
    if matching_method:
        stmt = stmt.where(DocumentLocationAnchor.matching_method == matching_method)
    if analysis_module:
        stmt = stmt.where(DocumentLocationAnchor.analysis_module == analysis_module)
    if analysis_id:
        stmt = stmt.where(DocumentLocationAnchor.document_analysis_id == analysis_id)
    stmt = stmt.order_by(DocumentLocationAnchor.created_at.desc())
    return list(db.execute(stmt).scalars())


def get_anchor_for_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    anchor_id: uuid.UUID,
) -> DocumentLocationAnchor:
    get_document_by_id(db, document_id)
    anchor = db.execute(
        select(DocumentLocationAnchor).where(
            DocumentLocationAnchor.id == anchor_id,
            DocumentLocationAnchor.document_id == document_id,
        )
    ).scalar_one_or_none()
    if anchor is None:
        raise AppError(
            "Document location anchor not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="anchor_not_found",
        )
    return anchor


def get_anchors_for_finding(
    db: Session,
    *,
    document_id: uuid.UUID,
    finding_id: str,
) -> list[DocumentLocationAnchor]:
    get_document_by_id(db, document_id)
    return list(
        db.execute(
            select(DocumentLocationAnchor)
            .where(
                DocumentLocationAnchor.document_id == document_id,
                DocumentLocationAnchor.finding_id == finding_id,
            )
            .order_by(DocumentLocationAnchor.created_at.desc())
        ).scalars()
    )
