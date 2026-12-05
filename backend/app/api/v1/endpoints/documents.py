import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.document import (
    DocumentContentResponse,
    DocumentDeleteResponse,
    DocumentListResponse,
    DocumentSummaryResponse,
)
from app.services.document_service import (
    delete_document_by_id,
    get_document_by_id,
    list_documents,
    upload_and_process_document,
)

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
