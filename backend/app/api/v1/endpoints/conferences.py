import uuid

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.conference import (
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
    update_conference,
)

router = APIRouter(prefix="/conferences", tags=["Conferences"])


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
