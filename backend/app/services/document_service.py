import uuid

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.models.annotation import GeneratedArtifact
from app.models.research_document import (
    ExtractionStatus,
    ProcessingStatus,
    ResearchDocument,
)
from app.modules.document import (
    extract_docx_content,
    extract_pdf_content,
    validate_manuscript_upload,
)
from app.services.storage_service import StorageService

logger = get_logger(__name__)


def upload_and_process_document(
    db: Session,
    *,
    filename: str | None,
    content_type: str | None,
    raw_bytes: bytes,
    storage: StorageService | None = None,
) -> ResearchDocument:
    """Validate a DOCX or PDF upload, store it safely, register DB record, and extract content."""
    validated = validate_manuscript_upload(
        filename=filename,
        content_type=content_type,
        raw_bytes=raw_bytes,
    )

    existing = db.execute(
        select(ResearchDocument).where(ResearchDocument.file_hash == validated.file_hash)
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            f"A document with identical content already exists (id: {existing.id}).",
            status_code=status.HTTP_409_CONFLICT,
            code="duplicate_document",
        )

    storage_service = storage or StorageService()
    document_id = uuid.uuid4()
    stored_filename = storage_service.save_original(
        document_id,
        validated.raw_bytes,
        file_extension=validated.file_extension,
    )

    doc_record = ResearchDocument(
        id=document_id,
        original_filename=validated.safe_filename,
        stored_filename=stored_filename,
        file_extension=validated.file_extension,
        file_size=validated.file_size,
        content_type=validated.content_type,
        file_hash=validated.file_hash,
        processing_status=ProcessingStatus.EXTRACTING.value,
        extraction_status=ExtractionStatus.IN_PROGRESS.value,
    )

    try:
        db.add(doc_record)
        db.commit()
        db.refresh(doc_record)
    except SQLAlchemyError as exc:
        db.rollback()
        storage_service.delete_original(stored_filename)
        logger.error("Database error registering document %s: %s", document_id, exc.__class__.__name__)
        raise AppError(
            "Unable to register document in database.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_error",
        ) from exc

    try:
        if validated.file_extension == ".pdf":
            extraction = extract_pdf_content(
                raw_bytes=validated.raw_bytes,
                original_filename=validated.safe_filename,
                file_size=validated.file_size,
            )
            scanned_info = extraction.content.get("scanned_detection") or {}
            doc_record.page_count = extraction.metadata.get("page_count")
            doc_record.is_scanned = bool(scanned_info.get("has_scanned_pages", False))
        else:
            extraction = extract_docx_content(
                raw_bytes=validated.raw_bytes,
                original_filename=validated.safe_filename,
                file_size=validated.file_size,
            )
            doc_record.page_count = None
            doc_record.is_scanned = False

        doc_record.document_metadata = extraction.metadata
        doc_record.extracted_content = extraction.content
        doc_record.processing_status = ProcessingStatus.EXTRACTED.value
        doc_record.extraction_status = (
            ExtractionStatus.COMPLETED_WITH_WARNINGS.value
            if extraction.has_warnings
            else ExtractionStatus.COMPLETED.value
        )
        doc_record.error_message = None
    except Exception as exc:
        logger.warning("Extraction failed for document %s: %s", document_id, exc)
        doc_record.processing_status = ProcessingStatus.FAILED.value
        doc_record.extraction_status = ExtractionStatus.FAILED.value
        doc_record.error_message = f"{validated.file_extension.lstrip('.').upper()} content extraction failed."

    try:
        db.commit()
        db.refresh(doc_record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error saving extraction for %s: %s", document_id, exc.__class__.__name__)
        raise AppError(
            "Unable to persist extraction results.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_error",
        ) from exc

    return doc_record


def list_documents(
    db: Session,
    *,
    skip: int = 0,
    limit: int = 20,
) -> tuple[list[ResearchDocument], int]:
    """Return paginated documents ordered by most recently created."""
    total = db.execute(select(func.count()).select_from(ResearchDocument)).scalar_one()
    items = list(
        db.execute(
            select(ResearchDocument)
            .order_by(ResearchDocument.created_at.desc())
            .offset(skip)
            .limit(limit)
        ).scalars()
    )
    return items, total


def get_document_by_id(db: Session, document_id: uuid.UUID) -> ResearchDocument:
    """Fetch a single document by UUID or raise 404."""
    doc_record = db.execute(
        select(ResearchDocument).where(ResearchDocument.id == document_id)
    ).scalar_one_or_none()
    if doc_record is None:
        raise AppError(
            "Document not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="document_not_found",
        )
    return doc_record


def delete_document_by_id(
    db: Session,
    document_id: uuid.UUID,
    *,
    storage: StorageService | None = None,
) -> None:
    """Delete a document record and its stored original file."""
    doc_record = get_document_by_id(db, document_id)
    stored_filename = doc_record.stored_filename
    processed_files = [
        fn
        for fn in db.execute(
            select(GeneratedArtifact.stored_filename).where(
                GeneratedArtifact.document_id == document_id,
                GeneratedArtifact.stored_filename.is_not(None),
            )
        ).scalars()
        if isinstance(fn, str) and fn
    ]
    storage_service = storage or StorageService()

    try:
        db.delete(doc_record)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error deleting document %s: %s", document_id, exc.__class__.__name__)
        raise AppError(
            "Unable to delete document from database.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_error",
        ) from exc

    storage_service.delete_original(stored_filename)
    for pf in processed_files:
        storage_service.delete_processed(pf)
