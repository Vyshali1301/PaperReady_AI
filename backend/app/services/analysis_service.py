from datetime import datetime, timezone
import uuid

from fastapi import status
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.models.document_analysis import AnalysisStatus, DocumentAnalysis
from app.models.location_anchor import DocumentLocationAnchor
from app.models.reference_verification import ReferenceVerification
from app.models.research_document import ProcessingStatus
from app.modules.ai_writing import analyze_writing_risk
from app.modules.citations import analyze_citations_and_references
from app.modules.citations.reference_verifier import verify_all_references
from app.modules.figures_tables import analyze_figures_tables_and_crossrefs
from app.modules.structure import analyze_structure_and_sections
from app.services.anchor_service import anchor_phase3_findings
from app.services.document_service import get_document_by_id
from app.services.storage_service import StorageService

logger = get_logger(__name__)


def run_document_analysis(
    db: Session,
    document_id: uuid.UUID,
    *,
    verify_external_references: bool = False,
    storage: StorageService | None = None,
) -> DocumentAnalysis:
    """Execute Phase 3 analysis modules on an already-extracted ResearchDocument."""
    doc_record = get_document_by_id(db, document_id)

    if (
        doc_record.processing_status != ProcessingStatus.EXTRACTED.value
        or not doc_record.extracted_content
    ):
        raise AppError(
            "Document is not ready for analysis because extraction has not completed.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="document_not_extracted",
        )

    in_progress = db.execute(
        select(DocumentAnalysis).where(
            DocumentAnalysis.document_id == document_id,
            DocumentAnalysis.status == AnalysisStatus.PROCESSING.value,
        )
    ).scalar_one_or_none()
    if in_progress is not None:
        raise AppError(
            "An analysis run is already in progress for this document.",
            status_code=status.HTTP_409_CONFLICT,
            code="analysis_in_progress",
        )

    now = datetime.now(timezone.utc)
    analysis = DocumentAnalysis(
        id=uuid.uuid4(),
        document_id=document_id,
        analysis_version=settings.ANALYSIS_VERSION,
        status=AnalysisStatus.PROCESSING.value,
        started_at=now,
    )

    try:
        db.add(analysis)
        db.commit()
        db.refresh(analysis)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to create analysis record for %s: %s", document_id, exc.__class__.__name__)
        raise AppError(
            "Unable to start document analysis.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_error",
        ) from exc

    try:
        storage_service = storage or StorageService()
        raw_docx_bytes = (
            storage_service.read_original_bytes(doc_record.stored_filename)
            if doc_record.file_extension == ".docx"
            else None
        )
        extracted_content = doc_record.extracted_content

        # Modules A & B: Structure & Section Content
        structure_result, section_result, struct_findings = analyze_structure_and_sections(
            extracted_content
        )

        # Modules C & D: Figures, Tables & Cross-References
        fig_tbl_result, xref_result, fig_findings = analyze_figures_tables_and_crossrefs(
            extracted_content,
            raw_docx_bytes=raw_docx_bytes,
        )

        # Modules E & F: Citations & Reference-List
        citations_result, references_result, cite_findings = analyze_citations_and_references(
            extracted_content,
            structure_result=structure_result,
            verify_external=verify_external_references,
        )

        # Module G: AI-Writing Risk Indicators
        writing_risk_result, risk_findings = analyze_writing_risk(
            extracted_content,
            structure_result=structure_result,
        )

        all_findings = [
            *struct_findings,
            *fig_findings,
            *cite_findings,
            *risk_findings,
        ]

        analysis.structure_result = structure_result
        analysis.section_result = section_result
        analysis.figures_tables_result = fig_tbl_result
        analysis.cross_reference_result = xref_result
        analysis.citations_result = citations_result
        analysis.references_result = references_result
        analysis.writing_risk_result = writing_risk_result
        analysis.findings = all_findings
        if verify_external_references and references_result.get("references"):
            _persist_reference_verifications(
                db,
                document_id=document_id,
                analysis_id=analysis.id,
                refs=references_result["references"],
            )
        anchor_phase3_findings(
            db,
            document=doc_record,
            analysis=analysis,
            findings=all_findings,
        )
        analysis.status = AnalysisStatus.COMPLETED.value
        analysis.completed_at = datetime.now(timezone.utc)
        analysis.error_message = None
    except Exception as exc:
        logger.warning("Phase 3 analysis failed for document %s: %s", document_id, exc)
        analysis.status = AnalysisStatus.FAILED.value
        analysis.completed_at = datetime.now(timezone.utc)
        analysis.error_message = f"Analysis failed during execution ({exc.__class__.__name__})."

    try:
        db.commit()
        db.refresh(analysis)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to persist analysis results for %s: %s", document_id, exc.__class__.__name__)
        raise AppError(
            "Unable to save analysis results.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_error",
        ) from exc

    return analysis


def get_latest_analysis_for_document(
    db: Session,
    document_id: uuid.UUID,
) -> DocumentAnalysis:
    """Return the most recent DocumentAnalysis for a document, or raise 404."""
    # Ensure document exists first
    get_document_by_id(db, document_id)

    analysis = db.execute(
        select(DocumentAnalysis)
        .where(DocumentAnalysis.document_id == document_id)
        .order_by(DocumentAnalysis.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if analysis is None:
        raise AppError(
            "No analysis found for this document. Trigger POST /api/v1/documents/{document_id}/analyze first.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="analysis_not_found",
        )
    return analysis


def _persist_reference_verifications(
    db: Session,
    *,
    document_id: uuid.UUID,
    analysis_id: uuid.UUID | None,
    refs: list[dict],
) -> list[ReferenceVerification]:
    """Replace persisted ReferenceVerification rows for this document with fresh results."""
    db.execute(delete(ReferenceVerification).where(ReferenceVerification.document_id == document_id))
    rows: list[ReferenceVerification] = []
    for idx, ref in enumerate(refs):
        v_status = ref.get("external_verification_status") or "VERIFICATION_UNAVAILABLE"
        verified_at_raw = ref.get("verified_at")
        if isinstance(verified_at_raw, str):
            try:
                verified_at = datetime.fromisoformat(verified_at_raw)
            except ValueError:
                verified_at = datetime.now(timezone.utc)
        else:
            verified_at = datetime.now(timezone.utc)

        matched_rec = ref.get("matched_record")
        if isinstance(matched_rec, dict) and ref.get("identity_evidence"):
            matched_rec = {**matched_rec, "_identity_evidence": ref.get("identity_evidence")}

        row = ReferenceVerification(
            id=uuid.uuid4(),
            document_id=document_id,
            document_analysis_id=analysis_id,
            ref_id=str(ref.get("ref_id") or f"ref-{idx + 1}"),
            ref_index=idx,
            raw_text=str(ref.get("raw_text") or ""),
            extracted_title=ref.get("title"),
            extracted_authors=ref.get("authors"),
            extracted_year=str(ref["year"]) if ref.get("year") is not None else None,
            extracted_doi=ref.get("doi"),
            verification_status=v_status,
            matched_record=matched_rec,
            mismatched_fields=ref.get("mismatched_fields") or [],
            source_provider=ref.get("source_provider"),
            source_url=ref.get("source_url"),
            doi_resolves=ref.get("doi_resolves"),
            explanation=str(ref.get("external_verification_reason") or ""),
            providers_checked=ref.get("providers_checked") or [],
            is_cached=bool(ref.get("is_cached", False)),
            verified_at=verified_at,
        )
        db.add(row)
        rows.append(row)
    return rows


def verify_document_references(
    db: Session,
    document_id: uuid.UUID,
    *,
    use_cache: bool = True,
    retry_incomplete_only: bool = False,
) -> dict:
    """Run multi-source scholarly verification for every reference in the document's latest analysis."""
    analysis = get_latest_analysis_for_document(db, document_id)
    refs = list((analysis.references_result or {}).get("references") or [])

    if retry_incomplete_only:
        existing_rows = (
            db.query(ReferenceVerification)
            .filter(ReferenceVerification.document_id == document_id)
            .all()
        )
        existing_by_ref = {r.ref_id: r for r in existing_rows}
        refs_to_verify: list[dict] = []
        reuse_map: dict[str, dict] = {}
        for ref in refs:
            rid = str(ref.get("ref_id") or "")
            prev = existing_by_ref.get(rid)
            if prev and prev.verification_status not in ("VERIFICATION_UNAVAILABLE", "PENDING"):
                matched = prev.matched_record if isinstance(prev.matched_record, dict) else None
                reuse_map[rid] = {
                    "verification_status": prev.verification_status,
                    "explanation": prev.explanation,
                    "matched_record": matched,
                    "identity_evidence": matched.get("_identity_evidence") if matched else None,
                    "mismatched_fields": prev.mismatched_fields or [],
                    "source_provider": prev.source_provider,
                    "source_url": prev.source_url,
                    "doi_resolves": prev.doi_resolves,
                    "is_cached": True,
                    "verified_at": prev.verified_at.isoformat() if prev.verified_at else None,
                    "providers_checked": prev.providers_checked or [],
                }
            else:
                refs_to_verify.append(ref)

        fresh_results, _ = verify_all_references(refs_to_verify, use_cache=use_cache)
        fresh_map = {str(r.get("ref_id") or ""): r for r in fresh_results}
        ver_results = [
            reuse_map.get(str(ref.get("ref_id") or "")) or fresh_map[str(ref.get("ref_id") or "")]
            for ref in refs
        ]
        summary = {"total_references": len(ver_results)}
        for st_key in ("VERIFIED", "METADATA_MISMATCH", "PARTIALLY_VERIFIED", "NOT_FOUND", "CONFLICTING_RECORDS", "VERIFICATION_UNAVAILABLE"):
            summary[st_key] = sum(1 for r in ver_results if r.get("verification_status") == st_key)
    else:
        ver_results, summary = verify_all_references(refs, use_cache=use_cache)

    updated_refs: list[dict] = []
    for ref, vres in zip(refs, ver_results):
        merged = dict(ref)
        merged["external_verification_status"] = vres["verification_status"]
        merged["external_verification_reason"] = vres["explanation"]
        merged["external_title"] = (vres.get("matched_record") or {}).get("title")
        merged["matched_record"] = vres.get("matched_record")
        merged["identity_evidence"] = vres.get("identity_evidence")
        merged["mismatched_fields"] = vres.get("mismatched_fields") or []
        merged["source_provider"] = vres.get("source_provider")
        merged["source_url"] = vres.get("source_url")
        merged["doi_resolves"] = vres.get("doi_resolves")
        merged["is_cached"] = vres.get("is_cached", False)
        merged["verified_at"] = vres.get("verified_at")
        merged["providers_checked"] = vres.get("providers_checked") or []
        updated_refs.append(merged)

    ref_res = dict(analysis.references_result or {})
    ref_res["external_verification_attempted"] = True
    ref_res["verification_summary"] = summary
    ref_res["references"] = updated_refs
    analysis.references_result = ref_res

    rows = _persist_reference_verifications(
        db,
        document_id=document_id,
        analysis_id=analysis.id,
        refs=updated_refs,
    )

    # Remove stale reference-verification findings and anchors before emitting fresh status-specific ones
    _REF_FINDING_PREFIXES = (
        "ref-metadata-mismatch-",
        "ref-conflicting-",
        "ref-not-found-",
        "ref-partially-verified-",
        "ref-unavailable-",
    )
    existing_findings = [
        f
        for f in (analysis.findings or [])
        if not (isinstance(f, dict) and str(f.get("finding_id") or "").startswith(_REF_FINDING_PREFIXES))
    ]
    stale_anchors = list(
        db.execute(
            select(DocumentLocationAnchor).where(
                DocumentLocationAnchor.document_analysis_id == analysis.id
            )
        ).scalars()
    )
    for sa in stale_anchors:
        if str(sa.finding_id or "").startswith(_REF_FINDING_PREFIXES):
            db.delete(sa)
    db.flush()

    existing_ids = {f.get("finding_id") for f in existing_findings if isinstance(f, dict)}
    new_ref_findings: list[dict] = []
    for ref in updated_refs:
        v_status = ref.get("external_verification_status")
        ref_id = ref.get("ref_id") or "ref"
        if v_status == "VERIFIED":
            # Verified references must not receive warning highlights or misleading warning comments
            continue
        if v_status == "METADATA_MISMATCH":
            fid = f"ref-metadata-mismatch-{ref_id}"
            mismatched_str = "; ".join(
                f"{m['field']}: cited '{m.get('cited')}' vs published '{m.get('published')}'"
                for m in (ref.get("mismatched_fields") or [])
            )
            f_obj = {
                "module_name": "citations",
                "finding_id": fid,
                "status": "ISSUE",
                "severity": "high",
                "short_description": f"Reference {ref_id} has bibliographic metadata mismatch ({ref.get('source_provider') or 'Scholarly API'}).",
                "detailed_explanation": f"{ref.get('external_verification_reason')} ({mismatched_str})",
                "evidence": [ref["raw_text"]],
                "location": "References",
                "confidence": "high",
                "limitations": "Metadata comparison is based on automated scholarly API records.",
                "suggested_action": f"Update {ref_id} to match the published record ({mismatched_str}).",
            }
            if fid not in existing_ids:
                existing_findings.append(f_obj)
                new_ref_findings.append(f_obj)
        elif v_status == "PARTIALLY_VERIFIED":
            fid = f"ref-partially-verified-{ref_id}"
            ie = ref.get("identity_evidence") or {}
            author_comp = ie.get("author_comparison") or {}
            uncertain_note = (
                "Provider author metadata is incomplete or missing"
                if author_comp.get("provider_authors_missing")
                else "Author or year details could not be fully confirmed automatically"
            )
            f_obj = {
                "module_name": "citations",
                "finding_id": fid,
                "status": "WARNING",
                "severity": "low",
                "short_description": f"Reference {ref_id} is partially verified ({ref.get('source_provider') or 'Scholarly API'}): {uncertain_note}.",
                "detailed_explanation": ref.get("external_verification_reason") or "",
                "evidence": [ref["raw_text"]],
                "location": "References",
                "confidence": "medium",
                "limitations": "Partial verification reflects incomplete metadata from external databases, not an error by itself.",
                "suggested_action": f"Manually confirm author list and publication details for {ref_id} via {ref.get('source_url') or 'the publisher record'}.",
            }
            if fid not in existing_ids:
                existing_findings.append(f_obj)
                new_ref_findings.append(f_obj)
        elif v_status == "CONFLICTING_RECORDS":
            fid = f"ref-conflicting-{ref_id}"
            f_obj = {
                "module_name": "citations",
                "finding_id": fid,
                "status": "WARNING",
                "severity": "medium",
                "short_description": f"Conflicting scholarly records found for {ref_id}.",
                "detailed_explanation": ref.get("external_verification_reason") or "",
                "evidence": [ref["raw_text"]],
                "location": "References",
                "confidence": "medium",
                "limitations": "External databases returned disagreeing metadata.",
                "suggested_action": f"Verify the publisher's official record for {ref_id}.",
            }
            if fid not in existing_ids:
                existing_findings.append(f_obj)
                new_ref_findings.append(f_obj)
        elif v_status == "NOT_FOUND":
            fid = f"ref-not-found-{ref_id}"
            f_obj = {
                "module_name": "citations",
                "finding_id": fid,
                "status": "WARNING",
                "severity": "medium",
                "short_description": f"Reference {ref_id} could not be matched in Crossref, OpenAlex, or Semantic Scholar.",
                "detailed_explanation": ref.get("external_verification_reason") or "",
                "evidence": [ref["raw_text"]],
                "location": "References",
                "confidence": "medium",
                "limitations": "An unindexed, recent, or regional publication may still be genuine; NOT_FOUND is not proof of fabrication.",
                "suggested_action": f"Double-check the title, authors, year, and DOI of {ref_id}.",
            }
            if fid not in existing_ids:
                existing_findings.append(f_obj)
                new_ref_findings.append(f_obj)
        elif v_status == "VERIFICATION_UNAVAILABLE":
            fid = f"ref-unavailable-{ref_id}"
            f_obj = {
                "module_name": "citations",
                "finding_id": fid,
                "status": "UNKNOWN",
                "severity": "info",
                "short_description": f"Verification unavailable for {ref_id} due to external provider failure or rate limiting.",
                "detailed_explanation": ref.get("external_verification_reason") or "",
                "evidence": [ref["raw_text"]],
                "location": "References",
                "confidence": "low",
                "limitations": "External scholarly APIs could not be reached; do not treat this as NOT_FOUND.",
                "suggested_action": f"Use 'Retry Incomplete' to re-check {ref_id} once external providers respond.",
            }
            if fid not in existing_ids:
                existing_findings.append(f_obj)
                new_ref_findings.append(f_obj)

    analysis.findings = existing_findings
    if new_ref_findings:
        doc_record = get_document_by_id(db, document_id)
        anchor_phase3_findings(
            db,
            document=doc_record,
            analysis=analysis,
            findings=new_ref_findings,
        )

    db.commit()
    return {"summary": summary, "items": rows}


def get_document_reference_verifications(
    db: Session,
    document_id: uuid.UUID,
) -> dict:
    """Return persisted reference verification records and summary for a document."""
    get_document_by_id(db, document_id)
    rows = list(
        db.execute(
            select(ReferenceVerification)
            .where(ReferenceVerification.document_id == document_id)
            .order_by(ReferenceVerification.ref_index.asc())
        ).scalars()
    )
    summary = {
        "total_references": len(rows),
        "VERIFIED": sum(1 for r in rows if r.verification_status == "VERIFIED"),
        "METADATA_MISMATCH": sum(1 for r in rows if r.verification_status == "METADATA_MISMATCH"),
        "PARTIALLY_VERIFIED": sum(1 for r in rows if r.verification_status == "PARTIALLY_VERIFIED"),
        "NOT_FOUND": sum(1 for r in rows if r.verification_status == "NOT_FOUND"),
        "CONFLICTING_RECORDS": sum(1 for r in rows if r.verification_status == "CONFLICTING_RECORDS"),
        "VERIFICATION_UNAVAILABLE": sum(1 for r in rows if r.verification_status == "VERIFICATION_UNAVAILABLE"),
    }
    return {"summary": summary, "items": rows}
