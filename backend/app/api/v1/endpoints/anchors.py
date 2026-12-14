import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.anchor import (
    DocumentAnchorListResponse,
    DocumentLocationAnchorResponse,
)
from app.services.anchor_service import (
    get_anchor_for_document,
    get_anchors_for_finding,
    list_document_anchors,
)

router = APIRouter(prefix="/documents/{document_id}", tags=["Document Anchors"])


@router.get("/anchors", response_model=DocumentAnchorListResponse)
def list_anchors_for_document(
    document_id: uuid.UUID,
    matching_method: str | None = Query(default=None),
    analysis_module: str | None = Query(default=None),
    analysis_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
) -> DocumentAnchorListResponse:
    items = list_document_anchors(
        db,
        document_id=document_id,
        matching_method=matching_method,
        analysis_module=analysis_module,
        analysis_id=analysis_id,
    )
    return DocumentAnchorListResponse(
        document_id=document_id,
        total=len(items),
        items=[DocumentLocationAnchorResponse.model_validate(i) for i in items],
    )


@router.get("/anchors/{anchor_id}", response_model=DocumentLocationAnchorResponse)
def read_document_anchor(
    document_id: uuid.UUID,
    anchor_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DocumentLocationAnchorResponse:
    anchor = get_anchor_for_document(db, document_id=document_id, anchor_id=anchor_id)
    return DocumentLocationAnchorResponse.model_validate(anchor)


@router.get("/findings/{finding_id}/anchors", response_model=list[DocumentLocationAnchorResponse])
def read_finding_anchors(
    document_id: uuid.UUID,
    finding_id: str,
    db: Session = Depends(get_db),
) -> list[DocumentLocationAnchorResponse]:
    anchors = get_anchors_for_finding(db, document_id=document_id, finding_id=finding_id)
    return [DocumentLocationAnchorResponse.model_validate(a) for a in anchors]
