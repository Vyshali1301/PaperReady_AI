import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.database.session import get_db
from app.schemas.document import (
    DocumentContentResponse,
    DocumentDeleteResponse,
    DocumentListResponse,
    DocumentPagesResponse,
    DocumentSummaryResponse,
)
from app.services.document_service import (
    delete_document_by_id,
    get_document_by_id,
    list_documents,
    upload_and_process_document,
)
from app.services.storage_service import StorageService

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post(
    "/upload",
    response_model=DocumentSummaryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> DocumentSummaryResponse:
    """Upload, validate, store, and extract content from a DOCX research manuscript."""
    raw_bytes = await file.read()
    doc_record = upload_and_process_document(
        db,
        filename=file.filename,
        content_type=file.content_type,
        raw_bytes=raw_bytes,
    )
    return DocumentSummaryResponse.model_validate(doc_record)


@router.get("", response_model=DocumentListResponse)
def list_uploaded_documents(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List uploaded documents with pagination (excludes full extracted content)."""
    items, total = list_documents(db, skip=skip, limit=limit)
    return DocumentListResponse(
        items=[DocumentSummaryResponse.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{document_id}", response_model=DocumentSummaryResponse)
def get_document_details(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DocumentSummaryResponse:
    """Return metadata and processing status for a single uploaded document."""
    doc_record = get_document_by_id(db, document_id)
    return DocumentSummaryResponse.model_validate(doc_record)


@router.get("/{document_id}/content", response_model=DocumentContentResponse)
def get_document_content(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DocumentContentResponse:
    """Return extracted text, structural information, warnings, and limitations."""
    doc_record = get_document_by_id(db, document_id)
    return DocumentContentResponse.model_validate(doc_record)


@router.get("/{document_id}/pages", response_model=DocumentPagesResponse)
def get_document_pages(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DocumentPagesResponse:
    """Return page-level extracted text, block bounding boxes, and scanned-page flags."""
    doc_record = get_document_by_id(db, document_id)
    content = doc_record.extracted_content or {}
    scanned_info = content.get("scanned_detection") or {}
    return DocumentPagesResponse(
        document_id=doc_record.id,
        file_extension=doc_record.file_extension,
        extraction_status=doc_record.extraction_status,
        page_count=doc_record.page_count,
        is_scanned=doc_record.is_scanned,
        ocr_available=False,
        scanned_pages=scanned_info.get("scanned_pages", []),
        pages=content.get("pages", []),
    )


@router.get("/{document_id}/file")
def read_original_document_file(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> Response:
    """Stream original uploaded manuscript bytes read-only for PDF viewer preview."""
    doc_record = get_document_by_id(db, document_id)
    raw_bytes = StorageService().read_original_bytes(doc_record.stored_filename)
    if raw_bytes is None:
        raise AppError(
            "Original document file could not be read from storage.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="original_file_missing",
        )
    media_type = (
        "application/pdf"
        if doc_record.file_extension.lower() == ".pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{doc_record.original_filename}"'},
    )


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def delete_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DocumentDeleteResponse:
    """Delete an uploaded document and its associated stored file."""
    delete_document_by_id(db, document_id)
    return DocumentDeleteResponse(
        id=document_id,
        deleted=True,
        message="Document and stored file deleted successfully.",
    )
