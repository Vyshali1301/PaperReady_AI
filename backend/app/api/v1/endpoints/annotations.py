import uuid

from fastapi import APIRouter, Body, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.annotation import ArtifactType
from app.schemas.annotation import (
    AnnotationListResponse,
    AnnotationsByModuleResponse,
    ArtifactListResponse,
    ArtifactSummaryResponse,
    FindingAnnotationResponse,
    GenerateAnnotatedDocxRequest,
    GenerateAnnotatedPdfRequest,
    GenerateAnnotationArtifactRequest,
    GeneratedArtifactResponse,
)
from app.services.annotation_service import (
    generate_reviewed_artifact,
    generate_reviewed_docx,
    generate_reviewed_pdf,
    get_artifact_annotations_by_module,
    get_artifact_for_document,
    get_artifact_summary,
    list_annotations_for_document,
    list_artifacts_for_document,
    read_artifact_download,
)

router = APIRouter(prefix="/documents/{document_id}", tags=["Document Annotations"])


@router.post(
    "/annotations/generate",
    response_model=GeneratedArtifactResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_unified_annotated_artifact(
    document_id: uuid.UUID,
    payload: GenerateAnnotationArtifactRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> GeneratedArtifactResponse:
    artifact = generate_reviewed_artifact(
        db,
        document_id=document_id,
        analysis_id=payload.analysis_id if payload else None,
        assessment_id=payload.assessment_id if payload else None,
        force_regenerate=payload.force_regenerate if payload else False,
    )
    return GeneratedArtifactResponse.model_validate(artifact)


@router.post(
    "/annotations/docx",
    response_model=GeneratedArtifactResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_annotated_docx(
    document_id: uuid.UUID,
    payload: GenerateAnnotatedDocxRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> GeneratedArtifactResponse:
    artifact = generate_reviewed_docx(
        db,
        document_id=document_id,
        analysis_id=payload.analysis_id if payload else None,
        assessment_id=payload.assessment_id if payload else None,
        force_regenerate=payload.force_regenerate if payload else False,
    )
    return GeneratedArtifactResponse.model_validate(artifact)


@router.post(
    "/annotations/pdf",
    response_model=GeneratedArtifactResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_annotated_pdf(
    document_id: uuid.UUID,
    payload: GenerateAnnotatedPdfRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> GeneratedArtifactResponse:
    artifact = generate_reviewed_pdf(
        db,
        document_id=document_id,
        analysis_id=payload.analysis_id if payload else None,
        assessment_id=payload.assessment_id if payload else None,
        force_regenerate=payload.force_regenerate if payload else False,
    )
    return GeneratedArtifactResponse.model_validate(artifact)


@router.get("/artifacts", response_model=ArtifactListResponse)
def list_document_artifacts(
    document_id: uuid.UUID,
    artifact_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> ArtifactListResponse:
    items = list_artifacts_for_document(
        db,
        document_id=document_id,
        artifact_type=artifact_type,
    )
    return ArtifactListResponse(
        document_id=document_id,
        total=len(items),
        items=[GeneratedArtifactResponse.model_validate(i) for i in items],
    )


@router.get("/annotations", response_model=AnnotationListResponse)
def read_document_annotations(
    document_id: uuid.UUID,
    artifact_type: str | None = Query(default=None),
    analysis_module: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AnnotationListResponse:
    items = list_annotations_for_document(
        db,
        document_id=document_id,
        skipped_only=False,
        artifact_type=artifact_type,
        analysis_module=analysis_module,
    )
    return AnnotationListResponse(
        document_id=document_id,
        total=len(items),
        items=[FindingAnnotationResponse.model_validate(i) for i in items],
    )


@router.get("/annotations/pdf", response_model=AnnotationListResponse)
def read_pdf_annotations(
    document_id: uuid.UUID,
    analysis_module: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AnnotationListResponse:
    items = list_annotations_for_document(
        db,
        document_id=document_id,
        skipped_only=False,
        artifact_type=ArtifactType.ANNOTATED_PDF.value,
        analysis_module=analysis_module,
    )
    return AnnotationListResponse(
        document_id=document_id,
        total=len(items),
        items=[FindingAnnotationResponse.model_validate(i) for i in items],
    )


@router.get("/annotations/skipped", response_model=AnnotationListResponse)
def read_skipped_annotations(
    document_id: uuid.UUID,
    artifact_type: str | None = Query(default=None),
    analysis_module: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AnnotationListResponse:
    items = list_annotations_for_document(
        db,
        document_id=document_id,
        skipped_only=True,
        artifact_type=artifact_type,
        analysis_module=analysis_module,
    )
    return AnnotationListResponse(
        document_id=document_id,
        total=len(items),
        items=[FindingAnnotationResponse.model_validate(i) for i in items],
    )


@router.get("/artifacts/{artifact_id}", response_model=GeneratedArtifactResponse)
def read_artifact_status(
    document_id: uuid.UUID,
    artifact_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> GeneratedArtifactResponse:
    artifact = get_artifact_for_document(db, document_id=document_id, artifact_id=artifact_id)
    return GeneratedArtifactResponse.model_validate(artifact)


@router.get("/artifacts/{artifact_id}/summary", response_model=ArtifactSummaryResponse)
def read_artifact_summary(
    document_id: uuid.UUID,
    artifact_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ArtifactSummaryResponse:
    summary = get_artifact_summary(db, document_id=document_id, artifact_id=artifact_id)
    return ArtifactSummaryResponse.model_validate(summary)


@router.get("/artifacts/{artifact_id}/annotations", response_model=AnnotationListResponse)
def read_artifact_annotations(
    document_id: uuid.UUID,
    artifact_id: uuid.UUID,
    analysis_module: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AnnotationListResponse:
    items = list_annotations_for_document(
        db,
        document_id=document_id,
        skipped_only=False,
        artifact_id=artifact_id,
        analysis_module=analysis_module,
    )
    return AnnotationListResponse(
        document_id=document_id,
        total=len(items),
        items=[FindingAnnotationResponse.model_validate(i) for i in items],
    )


@router.get("/artifacts/{artifact_id}/annotations/by-module", response_model=AnnotationsByModuleResponse)
def read_artifact_annotations_by_module(
    document_id: uuid.UUID,
    artifact_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> AnnotationsByModuleResponse:
    grouped = get_artifact_annotations_by_module(
        db,
        document_id=document_id,
        artifact_id=artifact_id,
    )
    total = sum(len(v) for v in grouped.values())
    return AnnotationsByModuleResponse(
        document_id=document_id,
        artifact_id=artifact_id,
        total=total,
        modules={
            mod: [FindingAnnotationResponse.model_validate(i) for i in items]
            for mod, items in grouped.items()
        },
    )


@router.get("/artifacts/{artifact_id}/annotations/skipped", response_model=AnnotationListResponse)
def read_artifact_skipped_annotations(
    document_id: uuid.UUID,
    artifact_id: uuid.UUID,
    analysis_module: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AnnotationListResponse:
    items = list_annotations_for_document(
        db,
        document_id=document_id,
        skipped_only=True,
        artifact_id=artifact_id,
        analysis_module=analysis_module,
    )
    return AnnotationListResponse(
        document_id=document_id,
        total=len(items),
        items=[FindingAnnotationResponse.model_validate(i) for i in items],
    )


@router.get("/artifacts/{artifact_id}/download")
def download_generated_artifact(
    document_id: uuid.UUID,
    artifact_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> Response:
    artifact, raw_bytes = read_artifact_download(db, document_id=document_id, artifact_id=artifact_id)
    media_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if artifact.artifact_type == "ANNOTATED_DOCX"
        else "application/pdf"
    )
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{artifact.download_filename}"',
        },
    )
