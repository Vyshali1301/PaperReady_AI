from datetime import datetime, timezone
from typing import Any
import uuid

from fastapi import status
import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.models.conference import (
    Conference,
    ConferenceEdition,
    ConferenceEvidence,
    ConferenceExtractionRun,
    ConferenceRequirement,
    ConferenceSource,
    ExtractionRunStatus,
    SourceFetchStatus,
)
from app.modules.conference import (
    build_conference_summary,
    compute_changes_summary,
    consolidate_and_detect_conflicts,
    extract_deadlines_from_page,
    extract_formatting_from_page,
    extract_submission_requirements_from_page,
    fetch_conference_page,
    parse_conference_html,
    validate_public_http_url,
)
from app.modules.conference.html_parser import ParsedConferencePage
from app.modules.conference.template_inspector import (
    fetch_and_inspect_template_url,
    inspect_docx_template_bytes,
)
from app.modules.conference.url_security import ResolverFn
from app.schemas.conference import (
    ConferenceAnalyzeUrlRequest,
    ConferenceCreateRequest,
    ConferenceEditionCreateRequest,
    ConferenceUpdateRequest,
)

logger = get_logger(__name__)

DEFAULT_TIMEZONE_ASSUMPTIONS: dict[str, Any] = {
    "reference_tz": "UTC",
    "ambiguous_tz_policy": "mark_uncertain",
    "no_time_expiry_grace_days": 1,
}


def create_conference(
    db: Session,
    payload: ConferenceCreateRequest,
    *,
    resolver: ResolverFn | None = None,
) -> Conference:
    """Validate URL, register a conference profile, and optionally create an initial edition."""
    validated = validate_public_http_url(payload.official_url, resolver=resolver)

    existing = db.execute(
        select(Conference).where(Conference.canonical_url_key == validated.canonical_key)
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            f"A conference with this official URL already exists (id: {existing.id}).",
            status_code=status.HTTP_409_CONFLICT,
            code="duplicate_conference",
        )

    conference = Conference(
        id=uuid.uuid4(),
        name=payload.name.strip(),
        acronym=payload.acronym.strip() if payload.acronym else None,
        official_url=validated.url,
        canonical_url_key=validated.canonical_key,
        description=payload.description.strip() if payload.description else None,
    )
    db.add(conference)

    if payload.year is not None or payload.edition_label.strip() or payload.location:
        edition = ConferenceEdition(
            id=uuid.uuid4(),
            conference_id=conference.id,
            year=payload.year,
            edition_label=payload.edition_label.strip(),
            official_url=validated.url,
            location=payload.location.strip() if payload.location else None,
        )
        db.add(edition)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            "Conference or edition already exists.",
            status_code=status.HTTP_409_CONFLICT,
            code="duplicate_conference",
        ) from exc

    return get_conference_by_id(db, conference.id)


def list_conferences(db: Session, *, skip: int = 0, limit: int = 20) -> tuple[list[Conference], int]:
    total = db.execute(select(func.count()).select_from(Conference)).scalar_one()
    items = list(
        db.execute(
            select(Conference)
            .options(selectinload(Conference.editions))
            .order_by(Conference.created_at.desc())
            .offset(skip)
            .limit(limit)
        ).scalars()
    )
    return items, total


def get_conference_by_id(db: Session, conference_id: uuid.UUID) -> Conference:
    conf = db.execute(
        select(Conference)
        .options(selectinload(Conference.editions))
        .where(Conference.id == conference_id)
    ).scalar_one_or_none()
    if conf is None:
        raise AppError("Conference not found.", status_code=status.HTTP_404_NOT_FOUND, code="conference_not_found")
    return conf


def update_conference(
    db: Session,
    conference_id: uuid.UUID,
    payload: ConferenceUpdateRequest,
    *,
    resolver: ResolverFn | None = None,
) -> Conference:
    conf = get_conference_by_id(db, conference_id)
    if payload.name is not None:
        conf.name = payload.name.strip()
    if payload.acronym is not None:
        conf.acronym = payload.acronym.strip() or None
    if payload.description is not None:
        conf.description = payload.description.strip() or None
    if payload.official_url is not None:
        validated = validate_public_http_url(payload.official_url, resolver=resolver)
        conf.official_url = validated.url
        conf.canonical_url_key = validated.canonical_key

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Conflicting conference URL.", status_code=status.HTTP_409_CONFLICT, code="duplicate_conference") from exc
    return get_conference_by_id(db, conference_id)


def delete_conference(db: Session, conference_id: uuid.UUID) -> None:
    conf = get_conference_by_id(db, conference_id)
    db.delete(conf)
    db.commit()


def create_edition(
    db: Session,
    conference_id: uuid.UUID,
    payload: ConferenceEditionCreateRequest,
    *,
    resolver: ResolverFn | None = None,
) -> ConferenceEdition:
    get_conference_by_id(db, conference_id)
    validated = validate_public_http_url(payload.official_url, resolver=resolver)

    edition = ConferenceEdition(
        id=uuid.uuid4(),
        conference_id=conference_id,
        year=payload.year,
        edition_label=payload.edition_label.strip(),
        official_url=validated.url,
        location=payload.location.strip() if payload.location else None,
    )
    db.add(edition)
    try:
        db.commit()
        db.refresh(edition)
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            "An edition with this year/label already exists for this conference.",
            status_code=status.HTTP_409_CONFLICT,
            code="duplicate_edition",
        ) from exc
    return edition


def get_edition_by_id(db: Session, conference_id: uuid.UUID, edition_id: uuid.UUID) -> ConferenceEdition:
    edition = db.execute(
        select(ConferenceEdition).where(
            ConferenceEdition.id == edition_id,
            ConferenceEdition.conference_id == conference_id,
        )
    ).scalar_one_or_none()
    if edition is None:
        raise AppError("Conference edition not found.", status_code=status.HTTP_404_NOT_FOUND, code="edition_not_found")
    return edition


def _upsert_source(
    db: Session,
    *,
    edition_id: uuid.UUID,
    url: str,
    page_type: str,
    page_title: str | None,
    http_status: int | None,
    fetch_status: str,
    fetched_at: datetime | None,
    error_message: str | None,
) -> ConferenceSource:
    existing = db.execute(
        select(ConferenceSource).where(
            ConferenceSource.edition_id == edition_id,
            ConferenceSource.url == url,
        )
    ).scalar_one_or_none()
    if existing is None:
        existing = ConferenceSource(
            id=uuid.uuid4(),
            edition_id=edition_id,
            url=url,
            page_type=page_type,
        )
        db.add(existing)
    existing.page_type = page_type
    existing.page_title = page_title
    existing.http_status = http_status
    existing.fetch_status = fetch_status
    existing.last_fetched_at = fetched_at
    existing.error_message = error_message
    return existing


def run_edition_extraction(
    db: Session,
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    *,
    is_refresh: bool = False,
    additional_urls: list[str] | None = None,
    resolver: ResolverFn | None = None,
    custom_client: httpx.Client | None = None,
) -> ConferenceExtractionRun:
    """
    Safely fetch official conference pages, extract evidence-backed requirements,
    preserve historical runs, and promote current requirements atomically.
    """
    edition = get_edition_by_id(db, conference_id, edition_id)

    in_progress = db.execute(
        select(ConferenceExtractionRun).where(
            ConferenceExtractionRun.edition_id == edition_id,
            ConferenceExtractionRun.status == ExtractionRunStatus.PROCESSING.value,
        )
    ).scalar_one_or_none()
    if in_progress is not None:
        raise AppError(
            "An extraction run is already in progress for this conference edition.",
            status_code=status.HTTP_409_CONFLICT,
            code="extraction_in_progress",
        )

    prev_run_count = db.execute(
        select(func.count()).select_from(ConferenceExtractionRun).where(
            ConferenceExtractionRun.edition_id == edition_id
        )
    ).scalar_one()

    now = datetime.now(timezone.utc)
    run = ConferenceExtractionRun(
        id=uuid.uuid4(),
        edition_id=edition_id,
        run_number=int(prev_run_count) + 1,
        status=ExtractionRunStatus.PROCESSING.value,
        is_refresh=is_refresh,
        reference_timestamp=now,
        timezone_assumptions=dict(DEFAULT_TIMEZONE_ASSUMPTIONS),
        started_at=now,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Build bounded queue of URLs to fetch
    queue: list[tuple[str, str]] = [(edition.official_url, "homepage")]
    for extra in (additional_urls or []):
        validated_extra = validate_public_http_url(extra, resolver=resolver)
        if not any(u == validated_extra.url for u, _ in queue):
            queue.append((validated_extra.url, "guidelines"))

    max_pages = settings.CONFERENCE_MAX_PAGES_PER_RUN
    fetched_urls: set[str] = set()
    succeeded_urls: set[str] = set()
    failed_urls: set[str] = set()
    source_map: dict[str, ConferenceSource] = {}
    all_candidates: list[dict[str, Any]] = []
    all_limitations: list[str] = []

    idx = 0
    while idx < len(queue) and len(fetched_urls) < max_pages:
        target_url, ptype = queue[idx]
        idx += 1
        if target_url in fetched_urls:
            continue
        fetched_urls.add(target_url)

        try:
            fetched = fetch_conference_page(
                target_url,
                resolver=resolver,
                custom_client=custom_client,
            )
            parsed = parse_conference_html(
                url=fetched.final_url,
                html=fetched.html,
                page_type=ptype,
            )
            src = _upsert_source(
                db,
                edition_id=edition_id,
                url=fetched.final_url,
                page_type=parsed.page_type,
                page_title=parsed.page_title,
                http_status=fetched.http_status,
                fetch_status=SourceFetchStatus.FETCHED.value,
                fetched_at=fetched.retrieved_at,
                error_message=None,
            )
            source_map[fetched.final_url] = src
            succeeded_urls.add(fetched.final_url)
            all_limitations.extend(parsed.limitations)

            all_candidates.extend(
                extract_deadlines_from_page(
                    parsed,
                    reference_timestamp=now,
                    retrieved_at=fetched.retrieved_at,
                )
            )
            all_candidates.extend(
                extract_formatting_from_page(parsed, retrieved_at=fetched.retrieved_at)
            )
            all_candidates.extend(
                extract_submission_requirements_from_page(parsed, retrieved_at=fetched.retrieved_at)
            )

            # Enqueue discovered same-origin relevant subpages within budget
            for link_url, link_type in parsed.discovered_links:
                if len(queue) >= max_pages:
                    break
                if not any(u == link_url for u, _ in queue):
                    queue.append((link_url, link_type))

        except AppError as exc:
            fetch_st = (
                SourceFetchStatus.UNSUPPORTED.value
                if exc.code == "unsupported_content_type"
                else SourceFetchStatus.FAILED.value
            )
            src = _upsert_source(
                db,
                edition_id=edition_id,
                url=target_url,
                page_type=ptype,
                page_title=None,
                http_status=None,
                fetch_status=fetch_st,
                fetched_at=datetime.now(timezone.utc),
                error_message=exc.message,
            )
            source_map[target_url] = src
            failed_urls.add(target_url)
            all_limitations.append(f"Failed to retrieve '{target_url}': {exc.message}")

    run.pages_attempted = len(fetched_urls)
    run.pages_succeeded = len(succeeded_urls)
    run.limitations = all_limitations or None

    if run.pages_succeeded == 0:
        # Failed run: preserve all existing is_current=True requirements untouched
        run.status = ExtractionRunStatus.FAILED.value
        run.error_message = "No official conference pages could be retrieved successfully."
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
        return run

    # Inspect up to 2 discovered DOCX/DOTX official templates
    inspected_templates: set[str] = set()
    for cand in list(all_candidates):
        if len(inspected_templates) >= 2:
            break
        if cand.get("requirement_key") == "official_template_url":
            tmpl_info = cand.get("normalized_value") or {}
            tmpl_url = tmpl_info.get("url")
            if isinstance(tmpl_url, str) and tmpl_url not in inspected_templates:
                inspected_templates.add(tmpl_url)
                tmpl_cands, tmpl_lims = fetch_and_inspect_template_url(
                    tmpl_url,
                    label=tmpl_info.get("label"),
                    resolver=resolver,
                    custom_client=custom_client,
                )
                all_candidates.extend(tmpl_cands)
                all_limitations.extend(tmpl_lims)
                if tmpl_cands:
                    _upsert_source(
                        db,
                        edition_id=edition_id,
                        url=tmpl_url,
                        page_type="template",
                        page_title=tmpl_info.get("label") or "Official Template",
                        http_status=200,
                        fetch_status=SourceFetchStatus.FETCHED.value,
                        fetched_at=datetime.now(timezone.utc),
                        error_message=None,
                    )

    is_partial = len(failed_urls) > 0
    run.status = ExtractionRunStatus.PARTIAL.value if is_partial else ExtractionRunStatus.COMPLETED.value
    run.limitations = all_limitations or None

    consolidated = consolidate_and_detect_conflicts(all_candidates)

    # Load previous current requirements for safe refresh promotion & diffing
    prev_current = list(
        db.execute(
            select(ConferenceRequirement)
            .options(selectinload(ConferenceRequirement.evidence_items))
            .where(
                ConferenceRequirement.edition_id == edition_id,
                ConferenceRequirement.is_current.is_(True),
            )
        ).scalars()
    )

    prev_snapshot = [
        {
            "category": r.category,
            "requirement_key": r.requirement_key,
            "value_fingerprint": r.value_fingerprint,
        }
        for r in prev_current
    ]
    run.changes_summary = compute_changes_summary(prev_snapshot, consolidated)

    try:
        # Transactional promotion:
        # On COMPLETED, demote all previous current requirements.
        # On PARTIAL, demote only requirements whose sources were re-fetched in this run,
        # preserving previously verified requirements from pages that failed to fetch.
        preserved_keys: set[tuple[str, str, str]] = set()
        for prev_req in prev_current:
            ev_urls = {ev.source_url for ev in prev_req.evidence_items}
            if is_partial and ev_urls and not (ev_urls & succeeded_urls):
                preserved_keys.add((prev_req.category, prev_req.requirement_key, prev_req.value_fingerprint))
                continue
            prev_req.is_current = False

        db.flush()

        for item in consolidated:
            if not item["evidence_items"]:
                continue
            fp_key = (item["category"], item["requirement_key"], item["value_fingerprint"])
            if fp_key in preserved_keys:
                continue

            req = ConferenceRequirement(
                id=uuid.uuid4(),
                edition_id=edition_id,
                extraction_run_id=run.id,
                category=item["category"],
                requirement_key=item["requirement_key"],
                raw_text=item["raw_text"],
                normalized_value=item["normalized_value"],
                value_fingerprint=item["value_fingerprint"],
                unit=item["unit"],
                conditions=item["conditions"],
                verification_status=item["verification_status"],
                is_current=True,
            )
            db.add(req)
            for ev in item["evidence_items"]:
                src_obj = source_map.get(ev["source_url"])
                db.add(
                    ConferenceEvidence(
                        id=uuid.uuid4(),
                        requirement_id=req.id,
                        source_id=src_obj.id if src_obj else None,
                        source_url=ev["source_url"],
                        source_page_title=ev["source_page_title"],
                        retrieved_at=ev["retrieved_at"],
                        supporting_excerpt=ev["supporting_excerpt"],
                        extraction_method=ev["extraction_method"],
                        notes=ev["notes"],
                    )
                )

        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error persisting conference extraction run %s: %s", run.id, exc.__class__.__name__)
        raise AppError(
            "Unable to save extracted conference requirements.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_error",
        ) from exc

    return run


def list_extraction_runs(
    db: Session,
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
) -> list[ConferenceExtractionRun]:
    get_edition_by_id(db, conference_id, edition_id)
    return list(
        db.execute(
            select(ConferenceExtractionRun)
            .where(ConferenceExtractionRun.edition_id == edition_id)
            .order_by(ConferenceExtractionRun.run_number.desc())
        ).scalars()
    )


def list_edition_sources(
    db: Session,
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
) -> list[ConferenceSource]:
    get_edition_by_id(db, conference_id, edition_id)
    return list(
        db.execute(
            select(ConferenceSource)
            .where(ConferenceSource.edition_id == edition_id)
            .order_by(ConferenceSource.created_at.asc())
        ).scalars()
    )


def list_edition_requirements(
    db: Session,
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    *,
    category: str | None = None,
    verification_status: str | None = None,
    include_history: bool = False,
) -> list[ConferenceRequirement]:
    get_edition_by_id(db, conference_id, edition_id)
    stmt = (
        select(ConferenceRequirement)
        .options(selectinload(ConferenceRequirement.evidence_items))
        .where(ConferenceRequirement.edition_id == edition_id)
    )
    if not include_history:
        stmt = stmt.where(ConferenceRequirement.is_current.is_(True))
    if category:
        stmt = stmt.where(ConferenceRequirement.category == category)
    if verification_status:
        stmt = stmt.where(ConferenceRequirement.verification_status == verification_status)
    stmt = stmt.order_by(ConferenceRequirement.created_at.asc())
    return list(db.execute(stmt).scalars())


def get_requirement_by_id(
    db: Session,
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    requirement_id: uuid.UUID,
) -> ConferenceRequirement:
    get_edition_by_id(db, conference_id, edition_id)
    req = db.execute(
        select(ConferenceRequirement)
        .options(selectinload(ConferenceRequirement.evidence_items))
        .where(
            ConferenceRequirement.id == requirement_id,
            ConferenceRequirement.edition_id == edition_id,
        )
    ).scalar_one_or_none()
    if req is None:
        raise AppError("Conference requirement not found.", status_code=status.HTTP_404_NOT_FOUND, code="requirement_not_found")
    return req


def get_edition_summary(
    db: Session,
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
) -> dict[str, Any]:
    conf = get_conference_by_id(db, conference_id)
    edition = get_edition_by_id(db, conference_id, edition_id)
    sources = list_edition_sources(db, conference_id, edition_id)
    runs = list_extraction_runs(db, conference_id, edition_id)
    latest_run = runs[0] if runs else None
    requirements = list_edition_requirements(db, conference_id, edition_id, include_history=False)
    return build_conference_summary(
        conference=conf,
        edition=edition,
        sources=sources,
        latest_run=latest_run,
        requirements=requirements,
    )


def confirm_edition_requirements(
    db: Session,
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
) -> ConferenceEdition:
    """Record explicit student confirmation of the conference edition's requirements."""
    edition = get_edition_by_id(db, conference_id, edition_id)
    edition.requirements_confirmed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(edition)
    return edition


def submit_manual_guidelines(
    db: Session,
    conference_id: uuid.UUID,
    edition_id: uuid.UUID,
    *,
    guidelines_text: str | None = None,
    template_bytes: bytes | None = None,
    template_filename: str | None = None,
) -> ConferenceExtractionRun:
    """Extract and promote requirements from manually provided guidelines text or DOCX template."""
    edition = get_edition_by_id(db, conference_id, edition_id)
    if not (guidelines_text and guidelines_text.strip()) and not template_bytes:
        raise AppError(
            "Provide either guidelines text or an official DOCX template file.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="manual_input_required",
        )

    now = datetime.now(timezone.utc)
    prev_run_count = db.execute(
        select(func.count()).select_from(ConferenceExtractionRun).where(
            ConferenceExtractionRun.edition_id == edition_id
        )
    ).scalar_one()

    run = ConferenceExtractionRun(
        id=uuid.uuid4(),
        edition_id=edition_id,
        run_number=int(prev_run_count) + 1,
        status=ExtractionRunStatus.PROCESSING.value,
        is_refresh=True,
        reference_timestamp=now,
        timezone_assumptions=dict(DEFAULT_TIMEZONE_ASSUMPTIONS),
        started_at=now,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    all_candidates: list[dict[str, Any]] = []
    all_limitations: list[str] = []

    if guidelines_text and guidelines_text.strip():
        blocks = [line.strip() for line in guidelines_text.splitlines() if line.strip()]
        manual_url = f"manual-guidelines://{edition.id}"
        parsed = ParsedConferencePage(
            url=manual_url,
            page_type="manual_guidelines",
            page_title="Manual Author Guidelines",
            headings=[],
            text_blocks=blocks,
            table_rows=[],
            discovered_links=[],
            visible_word_count=sum(len(b.split()) for b in blocks),
            is_likely_js_rendered=False,
            limitations=[],
        )
        all_candidates.extend(
            extract_deadlines_from_page(parsed, reference_timestamp=now, retrieved_at=now)
        )
        all_candidates.extend(extract_formatting_from_page(parsed, retrieved_at=now))
        all_candidates.extend(extract_submission_requirements_from_page(parsed, retrieved_at=now))
        for cand in all_candidates:
            cand["extraction_method"] = "manual_guidelines"

    if template_bytes:
        fname = template_filename or "official_template.docx"
        tmpl_cands, tmpl_lims = inspect_docx_template_bytes(
            template_bytes,
            source_url=f"manual-template://{fname}",
            source_title=f"Manual Template ({fname})",
            retrieved_at=now,
            extraction_method="manual_template_upload",
        )
        all_candidates.extend(tmpl_cands)
        all_limitations.extend(tmpl_lims)

    consolidated = consolidate_and_detect_conflicts(all_candidates)
    for item in consolidated:
        req_row = ConferenceRequirement(
            id=uuid.uuid4(),
            edition_id=edition_id,
            extraction_run_id=run.id,
            category=item["category"],
            requirement_key=item["requirement_key"],
            raw_text=item["raw_text"],
            normalized_value=item["normalized_value"],
            value_fingerprint=item["value_fingerprint"],
            unit=item["unit"],
            conditions=item["conditions"],
            verification_status=item["verification_status"],
            is_current=True,
        )
        db.add(req_row)
        for ev in item["evidence"]:
            db.add(
                ConferenceEvidence(
                    id=uuid.uuid4(),
                    requirement_id=req_row.id,
                    source_id=None,
                    source_url=ev["source_url"],
                    source_page_title=ev["source_page_title"],
                    retrieved_at=ev["retrieved_at"],
                    supporting_excerpt=ev["supporting_excerpt"],
                    extraction_method=ev["extraction_method"],
                    notes=ev["notes"],
                )
            )

    run.pages_attempted = 1
    run.pages_succeeded = 1
    run.status = ExtractionRunStatus.COMPLETED.value
    run.limitations = all_limitations or None
    run.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(run)
    return run


def analyze_conference_url(
    db: Session,
    payload: ConferenceAnalyzeUrlRequest,
    *,
    resolver: ResolverFn | None = None,
    custom_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Conference-first entrypoint: validate URL, register/reuse conference + edition, extract, and summarize."""
    validated = validate_public_http_url(payload.official_url, resolver=resolver)
    existing_conf = db.execute(
        select(Conference)
        .options(selectinload(Conference.editions))
        .where(Conference.canonical_url_key == validated.canonical_key)
    ).scalar_one_or_none()

    if existing_conf is None:
        inferred_name = (payload.name or "").strip() or (validated.hostname or "Conference").replace("www.", "")
        existing_conf = create_conference(
            db,
            ConferenceCreateRequest(
                name=inferred_name,
                official_url=validated.url,
                acronym=payload.acronym,
                year=payload.year,
                edition_label=payload.edition_label or (str(payload.year) if payload.year else "2026"),
            ),
            resolver=resolver,
        )
        edition = existing_conf.editions[0]
    else:
        edition_label = (payload.edition_label or "").strip()
        edition = next(
            (
                e
                for e in existing_conf.editions
                if e.year == payload.year and (not edition_label or e.edition_label == edition_label)
            ),
            existing_conf.editions[0] if existing_conf.editions else None,
        )
        if edition is None:
            edition = create_edition(
                db,
                existing_conf.id,
                ConferenceEditionCreateRequest(
                    year=payload.year,
                    edition_label=edition_label or "2026",
                    official_url=validated.url,
                ),
                resolver=resolver,
            )

    run = run_edition_extraction(
        db,
        existing_conf.id,
        edition.id,
        is_refresh=True,
        additional_urls=payload.additional_urls,
        resolver=resolver,
        custom_client=custom_client,
    )

    # Refresh conference name from homepage title if it was auto-inferred from hostname
    if not payload.name:
        sources = list_edition_sources(db, existing_conf.id, edition.id)
        homepage_src = next((s for s in sources if s.page_type == "homepage" and s.page_title), None)
        if homepage_src and homepage_src.page_title and existing_conf.name == (validated.hostname or "").replace("www.", ""):
            existing_conf.name = homepage_src.page_title[:255]
            db.commit()

    conf_refreshed = get_conference_by_id(db, existing_conf.id)
    edition_refreshed = get_edition_by_id(db, existing_conf.id, edition.id)
    summary = get_edition_summary(db, existing_conf.id, edition.id)
    website_accessible = run.status in (ExtractionRunStatus.COMPLETED.value, ExtractionRunStatus.PARTIAL.value)
    access_error = None if website_accessible else (run.error_message or "; ".join(run.limitations or []) or "Conference website could not be reached.")

    return {
        "conference": conf_refreshed,
        "edition": edition_refreshed,
        "extraction_run": run,
        "summary": summary,
        "website_accessible": website_accessible,
        "access_error": access_error,
    }
