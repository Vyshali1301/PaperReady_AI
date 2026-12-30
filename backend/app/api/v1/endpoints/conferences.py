import uuid

from fastapi import APIRouter, Body, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.conference import (
    ConferenceAnalyzeUrlRequest,
    ConferenceAnalyzeUrlResponse,
    ConferenceCreateRequest,
    ConferenceDeleteResponse,
    ConferenceEditionCreateRequest,
    ConferenceEditionResponse,
    ConferenceExtractRequest,
    ConferenceExtractionRunResponse,
    ConferenceListResponse,
    ConferenceRequirementResponse,
    ConferenceResponse,
    ConferenceSourceResponse,
    ConferenceSummaryResponse,
    ConferenceUpdateRequest,
)
from app.services.conference_service import (
    analyze_conference_url,
    confirm_edition_requirements,
    create_conference,
    create_edition,
    delete_conference,
    get_conference_by_id,
    get_edition_by_id,
    get_edition_summary,
    get_requirement_by_id,
    list_conferences,
    list_edition_requirements,
    list_edition_sources,
    list_extraction_runs,
    run_edition_extraction,
    submit_manual_guidelines,
    update_conference,
)

router = APIRouter(prefix="/conferences", tags=["Conferences"])


@router.post("/analyze-url", response_model=ConferenceAnalyzeUrlResponse, status_code=status.HTTP_200_OK)
def analyze_conference_by_url(
    payload: ConferenceAnalyzeUrlRequest,
    db: Session = Depends(get_db),
) -> ConferenceAnalyzeUrlResponse:
    result = analyze_conference_url(db, payload)
    return ConferenceAnalyzeUrlResponse(
        conference=ConferenceResponse.model_validate(result["conference"]),
        edition=ConferenceEditionResponse.model_validate(result["edition"]),
        extraction_run=ConferenceExtractionRunResponse.model_validate(result["extraction_run"]),
        summary=ConferenceSummaryResponse(**result["summary"]),
        website_accessible=result["website_accessible"],
        access_error=result["access_error"],
    )


@router.post("", response_model=ConferenceResponse, status_code=status.HTTP_201_CREATED)
def register_conference(
    payload: ConferenceCreateRequest,
    db: Session = Depends(get_db),
) -> ConferenceResponse:
    conf = create_conference(db, payload)
    return ConferenceResponse.model_validate(conf)


@router.get("", response_model=ConferenceListResponse)
def list_all_conferences(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> ConferenceListResponse:
    items, total = list_conferences(db, skip=skip, limit=limit)
    return ConferenceListResponse(
        items=[ConferenceResponse.model_validate(c) for c in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{conference_id}", response_model=ConferenceResponse)
def read_conference(
    conference_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ConferenceResponse:
    conf = get_conference_by_id(db, conference_id)
    return ConferenceResponse.model_validate(conf)


@router.patch("/{conference_id}", response_model=ConferenceResponse)
def patch_conference(
    conference_id: uuid.UUID,
    payload: ConferenceUpdateRequest,
    db: Session = Depends(get_db),
) -> ConferenceResponse:
    conf = update_conference(db, conference_id, payload)
    return ConferenceResponse.model_validate(conf)


@router.delete("/{conference_id}", response_model=ConferenceDeleteResponse)
def remove_conference(
    conference_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ConferenceDeleteResponse:
    delete_conference(db, conference_id)
    return ConferenceDeleteResponse(
        id=conference_id,
        deleted=True,
        message="Conference and associated editions, runs, requirements, and evidence deleted.",
    )


@router.post(
    "/{conference_id}/editions",
    response_model=ConferenceEditionResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_conference_edition(
    conference_id: uuid.UUID,
    payload: ConferenceEditionCreateRequest,
    db: Session = Depends(get_db),
) -> ConferenceEditionResponse:
    edition = create_edition(db, conference_id, payload)
    return ConferenceEditionResponse.model_validate(edition)


@router.get("/{conference_id}/editions/{edition_id}", response_model=ConferenceEditionResponse)
def read_conference_edition(
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ConferenceEditionResponse:
    edition = get_edition_by_id(db, conference_id, edition_id)
    return ConferenceEditionResponse.model_validate(edition)


@router.post(
    "/{conference_id}/editions/{edition_id}/extract",
    response_model=ConferenceExtractionRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def extract_conference_requirements(
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    payload: ConferenceExtractRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> ConferenceExtractionRunResponse:
    is_refresh = payload.refresh if payload else False
    additional = payload.additional_urls if payload else []
    run = run_edition_extraction(
        db,
        conference_id,
        edition_id,
        is_refresh=is_refresh,
        additional_urls=additional,
    )
    return ConferenceExtractionRunResponse.model_validate(run)


@router.get(
    "/{conference_id}/editions/{edition_id}/extractions",
    response_model=list[ConferenceExtractionRunResponse],
)
def read_extraction_history(
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[ConferenceExtractionRunResponse]:
    runs = list_extraction_runs(db, conference_id, edition_id)
    return [ConferenceExtractionRunResponse.model_validate(r) for r in runs]


@router.get(
    "/{conference_id}/editions/{edition_id}/requirements",
    response_model=list[ConferenceRequirementResponse],
)
def read_edition_requirements(
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    category: str | None = Query(default=None),
    verification_status: str | None = Query(default=None, alias="status"),
    include_history: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[ConferenceRequirementResponse]:
    reqs = list_edition_requirements(
        db,
        conference_id,
        edition_id,
        category=category,
        verification_status=verification_status,
        include_history=include_history,
    )
    return [ConferenceRequirementResponse.model_validate(r) for r in reqs]


@router.get(
    "/{conference_id}/editions/{edition_id}/requirements/{requirement_id}",
    response_model=ConferenceRequirementResponse,
)
def read_requirement_detail(
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    requirement_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ConferenceRequirementResponse:
    req = get_requirement_by_id(db, conference_id, edition_id, requirement_id)
    return ConferenceRequirementResponse.model_validate(req)


@router.get(
    "/{conference_id}/editions/{edition_id}/sources",
    response_model=list[ConferenceSourceResponse],
)
def read_edition_sources(
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[ConferenceSourceResponse]:
    sources = list_edition_sources(db, conference_id, edition_id)
    return [ConferenceSourceResponse.model_validate(s) for s in sources]


@router.get(
    "/{conference_id}/editions/{edition_id}/summary",
    response_model=ConferenceSummaryResponse,
)
def read_edition_summary(
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ConferenceSummaryResponse:
    summary = get_edition_summary(db, conference_id, edition_id)
    return ConferenceSummaryResponse(**summary)


@router.post(
    "/{conference_id}/editions/{edition_id}/manual-guidelines",
    response_model=ConferenceSummaryResponse,
)
async def upload_manual_guidelines(
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    guidelines_text: str | None = Form(default=None),
    template_file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
) -> ConferenceSummaryResponse:
    template_bytes = await template_file.read() if template_file is not None else None
    template_filename = template_file.filename if template_file is not None else None
    submit_manual_guidelines(
        db,
        conference_id,
        edition_id,
        guidelines_text=guidelines_text,
        template_bytes=template_bytes,
        template_filename=template_filename,
    )
    summary = get_edition_summary(db, conference_id, edition_id)
    return ConferenceSummaryResponse(**summary)


@router.post(
    "/{conference_id}/editions/{edition_id}/confirm",
    response_model=ConferenceEditionResponse,
)
def confirm_requirements(
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ConferenceEditionResponse:
    edition = confirm_edition_requirements(db, conference_id, edition_id)
    return ConferenceEditionResponse.model_validate(edition)
