from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from difflib import SequenceMatcher
import re
import threading
import time
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import settings

VERIFICATION_STATUSES = (
    "VERIFIED",
    "METADATA_MISMATCH",
    "PARTIALLY_VERIFIED",
    "NOT_FOUND",
    "CONFLICTING_RECORDS",
    "VERIFICATION_UNAVAILABLE",
)

_DOI_STRICT_RE = re.compile(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_YEAR_DIGITS_RE = re.compile(r"(19|20)\d{2}")

_CACHE_LOCK = threading.Lock()
_VERIFICATION_CACHE: dict[tuple[str, str, str, str], tuple[float, dict[str, Any]]] = {}


def clear_verification_cache() -> None:
    """Clear in-memory reference verification cache (used in tests and forced refreshes)."""
    with _CACHE_LOCK:
        _VERIFICATION_CACHE.clear()


class _RateLimiter:
    """Simple thread-safe token-spacing rate limiter."""

    def __init__(self, rps: float) -> None:
        self._min_interval = 1.0 / max(rps, 0.5)
        self._lock = threading.Lock()
        self._last_ts = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_ts
            if elapsed < self._min_interval:
                time.sleep(self._min_interval - elapsed)
            self._last_ts = time.monotonic()


_RATE_LIMITER = _RateLimiter(settings.REFERENCE_VERIFY_RATE_LIMIT_RPS)


def _normalize_text(text: str | None) -> str:
    if not text:
        return ""
    cleaned = _NON_ALNUM_RE.sub(" ", text.lower())
    return " ".join(cleaned.split())


def _title_similarity(cited_title: str | None, candidate_title: str | None) -> float:
    a = _normalize_text(cited_title)
    b = _normalize_text(candidate_title)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    seq = SequenceMatcher(None, a, b).ratio()
    ta = set(a.split())
    tb = set(b.split())
    jaccard = len(ta & tb) / len(ta | tb) if (ta and tb) else 0.0
    return round(max(seq, 0.6 * seq + 0.4 * jaccard), 3)


def _extract_surnames(authors_str: str | None) -> set[str]:
    if not authors_str:
        return set()
    cleaned = re.sub(r"\bet\s+al\.?", " ", authors_str, flags=re.I)
    # Strip single-letter initials like "L." or "X." while preserving 2-letter surnames like "Li", "He"
    cleaned = re.sub(r"\b[A-Za-z]\.(?:\s*[A-Za-z]\.)*", " ", cleaned)
    tokens = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ'-]{2,}", cleaned)
    stop = {"and", "the", "for", "van", "von", "der", "den", "del", "de", "la", "et", "al"}
    return {t.lower() for t in tokens if t.lower() not in stop and len(t) >= 2}


def _extract_year_int(year_str: Any) -> int | None:
    if year_str is None:
        return None
    m = _YEAR_DIGITS_RE.search(str(year_str))
    return int(m.group(0)) if m else None


def _request_json(
    client: httpx.Client,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    use_rate_limit: bool = True,
) -> tuple[int | None, dict[str, Any] | None, str | None]:
    """Perform HTTP GET with retries on transient 429/5xx/network errors."""
    max_retries = max(0, settings.REFERENCE_VERIFY_MAX_RETRIES)
    last_err: str | None = None
    for attempt in range(max_retries + 1):
        if use_rate_limit:
            _RATE_LIMITER.wait()
        try:
            resp = client.get(url, headers=headers, params=params)
            if resp.status_code == 200:
                return 200, resp.json(), None
            if resp.status_code == 404:
                return 404, None, None
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                time.sleep(0.25 * (2**attempt))
                continue
            return resp.status_code, None, f"HTTP {resp.status_code}"
        except (httpx.TimeoutException, httpx.HTTPError, ValueError) as exc:
            last_err = exc.__class__.__name__
            if attempt < max_retries:
                time.sleep(0.25 * (2**attempt))
                continue
            return None, None, last_err
    return None, None, last_err or "request_failed"


def _parse_crossref_work(msg: dict[str, Any]) -> dict[str, Any]:
    titles = msg.get("title") or []
    title = titles[0] if isinstance(titles, list) and titles else None
    authors_raw = msg.get("author") or []
    authors = [
        " ".join(p for p in [a.get("given"), a.get("family")] if p).strip()
        for a in authors_raw
        if isinstance(a, dict)
    ]
    year = None
    for key in ("published-print", "published-online", "issued", "created"):
        dp = (msg.get(key) or {}).get("date-parts")
        if isinstance(dp, list) and dp and isinstance(dp[0], list) and dp[0]:
            year = dp[0][0]
            break
    containers = msg.get("container-title") or []
    venue = containers[0] if isinstance(containers, list) and containers else None
    doi = msg.get("DOI")
    return {
        "provider": "Crossref",
        "title": title,
        "authors": [a for a in authors if a],
        "year": year,
        "venue": venue,
        "doi": doi,
        "url": msg.get("URL") or (f"https://doi.org/{doi}" if doi else None),
    }


def _parse_openalex_work(work: dict[str, Any]) -> dict[str, Any]:
    authors = [
        (a.get("author") or {}).get("display_name")
        for a in (work.get("authorships") or [])
        if isinstance(a, dict)
    ]
    doi_raw = work.get("doi") or ""
    doi = doi_raw.replace("https://doi.org/", "").replace("http://doi.org/", "") or None
    venue = ((work.get("primary_location") or {}).get("source") or {}).get("display_name")
    return {
        "provider": "OpenAlex",
        "title": work.get("title") or work.get("display_name"),
        "authors": [a for a in authors if a],
        "year": work.get("publication_year"),
        "venue": venue,
        "doi": doi,
        "url": work.get("id") or (f"https://doi.org/{doi}" if doi else None),
    }


def _parse_s2_paper(paper: dict[str, Any]) -> dict[str, Any]:
    authors = [a.get("name") for a in (paper.get("authors") or []) if isinstance(a, dict) and a.get("name")]
    ext_ids = paper.get("externalIds") or {}
    doi = ext_ids.get("DOI")
    return {
        "provider": "Semantic Scholar",
        "title": paper.get("title"),
        "authors": authors,
        "year": paper.get("year"),
        "venue": paper.get("venue"),
        "doi": doi,
        "url": paper.get("url") or (f"https://doi.org/{doi}" if doi else None),
    }


def _query_crossref(
    client: httpx.Client,
    *,
    doi: str | None,
    title: str | None,
    authors: str | None,
) -> tuple[list[dict[str, Any]], bool, str | None]:
    if not settings.CROSSREF_ENABLED:
        return [], False, "disabled"
    ua = "PaperReadyAI/1.0"
    if settings.CROSSREF_MAILTO:
        ua = f"{ua} (mailto:{settings.CROSSREF_MAILTO})"
    headers = {"User-Agent": ua}
    base = settings.CROSSREF_BASE_URL.rstrip("/")

    if doi:
        code, data, err = _request_json(client, f"{base}/works/{quote(doi, safe='/')}", headers=headers)
        if code == 200 and data and isinstance(data.get("message"), dict):
            return [_parse_crossref_work(data["message"])], True, None
        if code is None or (code >= 500 or code == 429):
            return [], False, err or f"HTTP {code}"
        if not title:
            return [], True, None

    if title:
        q = f"{title} {authors or ''}".strip()
        code, data, err = _request_json(
            client,
            f"{base}/works",
            headers=headers,
            params={"query.bibliographic": q, "rows": 3},
        )
        if code == 200 and data:
            items = (data.get("message") or {}).get("items") or []
            return [_parse_crossref_work(it) for it in items if isinstance(it, dict)], True, None
        if code == 404:
            return [], True, None
        return [], False, err or f"HTTP {code}"

    return [], True, None


def _query_openalex(
    client: httpx.Client,
    *,
    doi: str | None,
    title: str | None,
) -> tuple[list[dict[str, Any]], bool, str | None]:
    if not settings.OPENALEX_ENABLED:
        return [], False, "disabled"
    base = settings.OPENALEX_BASE_URL.rstrip("/")
    headers = {"User-Agent": "PaperReadyAI/1.0"}

    if doi:
        code, data, err = _request_json(client, f"{base}/works/https://doi.org/{quote(doi, safe='/')}", headers=headers)
        if code == 200 and data and isinstance(data, dict) and data.get("id"):
            return [_parse_openalex_work(data)], True, None
        if code is None or (code >= 500 or code == 429):
            return [], False, err or f"HTTP {code}"
        if not title:
            return [], True, None

    if title:
        code, data, err = _request_json(
            client,
            f"{base}/works",
            headers=headers,
            params={"search": title, "per-page": 3},
        )
        if code == 200 and data:
            results = data.get("results") or []
            return [_parse_openalex_work(w) for w in results if isinstance(w, dict)], True, None
        if code == 404:
            return [], True, None
        return [], False, err or f"HTTP {code}"

    return [], True, None


def _query_semantic_scholar(
    client: httpx.Client,
    *,
    doi: str | None,
    title: str | None,
) -> tuple[list[dict[str, Any]], bool, str | None]:
    if not settings.SEMANTIC_SCHOLAR_ENABLED:
        return [], False, "disabled"
    base = settings.SEMANTIC_SCHOLAR_BASE_URL.rstrip("/")
    headers: dict[str, str] = {"User-Agent": "PaperReadyAI/1.0"}
    if settings.SEMANTIC_SCHOLAR_API_KEY:
        headers["x-api-key"] = settings.SEMANTIC_SCHOLAR_API_KEY
    fields = "title,authors,year,venue,externalIds,url"

    if doi:
        code, data, err = _request_json(
            client,
            f"{base}/paper/DOI:{quote(doi, safe='/')}",
            headers=headers,
            params={"fields": fields},
        )
        if code == 200 and data and data.get("title"):
            return [_parse_s2_paper(data)], True, None
        if code is None or (code >= 500 or code == 429):
            return [], False, err or f"HTTP {code}"
        if not title:
            return [], True, None

    if title:
        code, data, err = _request_json(
            client,
            f"{base}/paper/search",
            headers=headers,
            params={"query": title, "limit": 3, "fields": fields},
        )
        if code == 200 and data:
            papers = data.get("data") or []
            return [_parse_s2_paper(p) for p in papers if isinstance(p, dict)], True, None
        if code == 404:
            return [], True, None
        return [], False, err or f"HTTP {code}"

    return [], True, None


def _check_doi_resolver(client: httpx.Client, doi: str | None) -> tuple[bool | None, str | None]:
    if not doi or not settings.DOI_RESOLVER_ENABLED:
        return None, None
    base = settings.DOI_RESOLVER_BASE_URL.rstrip("/")
    code, data, err = _request_json(client, f"{base}/api/handles/{quote(doi, safe='/')}")
    if code == 200 and data and data.get("responseCode") == 1:
        return True, f"https://doi.org/{doi}"
    if code == 404 or (data and data.get("responseCode") == 100):
        return False, None
    return None, err


_ARTIFACT_TITLE_RE = re.compile(r"^(?:figure|fig\.?|table|tab\.?|supplementary)\s+\d+", re.I)


def _is_non_paper_artifact(cand_title: str | None, cited_title: str | None) -> bool:
    if not cand_title:
        return True
    if _ARTIFACT_TITLE_RE.match(cand_title.strip()) and not _ARTIFACT_TITLE_RE.match((cited_title or "").strip()):
        return True
    return False


def _score_candidate(ref: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """Stage B: Compute normalized title, author, year, DOI, and venue similarity metrics."""
    cited_title = ref.get("title")
    cited_year = _extract_year_int(ref.get("year"))
    cited_surnames = _extract_surnames(ref.get("authors"))
    cited_doi = (ref.get("doi") or "").strip().lower() or None
    cited_venue = _normalize_text(ref.get("venue"))

    cand_title = candidate.get("title")
    cand_year = _extract_year_int(candidate.get("year"))
    cand_surnames = _extract_surnames(" ".join(candidate.get("authors") or []))
    cand_doi = (candidate.get("doi") or "").strip().lower() or None
    cand_venue = _normalize_text(candidate.get("venue"))

    title_sim = _title_similarity(cited_title, cand_title)
    doi_match = bool(cited_doi and cand_doi and cited_doi == cand_doi)

    if cited_surnames and cand_surnames:
        author_overlap_score = round(len(cited_surnames & cand_surnames) / len(cited_surnames), 3)
    else:
        author_overlap_score = 0.0

    year_diff = abs(cited_year - cand_year) if (cited_year is not None and cand_year is not None) else None

    venue_sim = 0.0
    if cited_venue and cand_venue:
        if cand_venue in cited_venue or cited_venue in cand_venue:
            venue_sim = 1.0
        else:
            vt1 = set(cited_venue.split())
            vt2 = set(cand_venue.split())
            venue_sim = round(len(vt1 & vt2) / min(len(vt1), len(vt2)), 3) if (vt1 and vt2) else 0.0

    if doi_match:
        identity_confidence = round(0.55 + 0.35 * title_sim + 0.10 * author_overlap_score, 3)
    else:
        year_bonus = 0.10 if year_diff == 0 else (0.05 if year_diff == 1 else 0.0)
        identity_confidence = round(0.65 * title_sim + 0.25 * author_overlap_score + year_bonus, 3)

    return {
        "title_similarity": title_sim,
        "author_overlap_score": author_overlap_score,
        "year_diff": year_diff,
        "doi_match": doi_match,
        "venue_similarity": venue_sim,
        "identity_confidence": identity_confidence,
        "has_cited_authors": bool(cited_surnames),
        "has_cand_authors": bool(cand_surnames),
    }


def _verify_candidate_identity(ref: dict[str, Any], scores: dict[str, Any]) -> str:
    """
    Stage C: Classify candidate identity strength into 'strong', 'partial', or 'none'.

    - 'strong': DOI matches (with consistent title) OR strong title + author consistency.
    - 'partial': Exact/near-exact title (>=0.90) with missing provider authors or year/venue match
                 where authors differ/partially overlap, OR moderate title (>=0.74) with >=0.50 author overlap.
    - 'none': Insufficient evidence (unrelated topic or keyword-only overlap).
    """
    if scores["doi_match"]:
        if (not ref.get("title")) or scores["title_similarity"] >= 0.45:
            return "strong"
        return "none"

    t_sim = scores["title_similarity"]
    a_ov = scores["author_overlap_score"]
    y_diff = scores["year_diff"]
    v_sim = scores["venue_similarity"]

    if t_sim >= 0.85:
        if scores["has_cited_authors"] and scores["has_cand_authors"]:
            if a_ov >= 0.33:
                return "strong"
            # Exact/near-exact title with matching year or venue, but differing/low author overlap -> partial
            if t_sim >= 0.90 and ((y_diff is not None and y_diff <= 1) or v_sim >= 0.50):
                return "partial"
            return "none"
        # Missing provider or cited author metadata on an exact/near-exact title -> partial (never NOT_FOUND)
        return "partial"

    if t_sim >= 0.74 and a_ov >= 0.50 and (y_diff is None or y_diff <= 1):
        return "partial"

    return "none"


def _compare_metadata(
    ref: dict[str, Any],
    candidate: dict[str, Any],
    scores: dict[str, Any],
) -> list[dict[str, Any]]:
    """Stage D: Compare cited metadata against an identity-verified candidate."""
    mismatches: list[dict[str, Any]] = []
    cited_doi = (ref.get("doi") or "").strip().lower() or None
    cand_doi = (candidate.get("doi") or "").strip().lower() or None
    cited_title = ref.get("title")
    cand_title = candidate.get("title")
    cited_year = _extract_year_int(ref.get("year"))
    cand_year = _extract_year_int(candidate.get("year"))

    if cited_doi and cand_doi and cited_doi != cand_doi:
        mismatches.append({"field": "doi", "cited": cited_doi, "published": cand_doi})

    if cited_title and cand_title and scores["title_similarity"] < 0.78:
        mismatches.append({"field": "title", "cited": cited_title, "published": cand_title})

    if cited_year is not None and cand_year is not None and abs(cited_year - cand_year) > 1:
        mismatches.append({"field": "year", "cited": str(cited_year), "published": str(cand_year)})

    if scores["has_cited_authors"] and scores["has_cand_authors"] and scores["author_overlap_score"] == 0.0:
        mismatches.append(
            {
                "field": "authors",
                "cited": ref.get("authors"),
                "published": ", ".join((candidate.get("authors") or [])[:5]),
            }
        )

    return mismatches


def _detect_conflicting_records(candidates: list[dict[str, Any]]) -> bool:
    """Detect when two providers return substantially different metadata for the same paper."""
    by_provider: dict[str, dict[str, Any]] = {}
    for c in candidates:
        by_provider.setdefault(c["provider"], c)
    recs = list(by_provider.values())
    if len(recs) < 2:
        return False
    first = recs[0]
    for other in recs[1:]:
        sim = _title_similarity(first.get("title"), other.get("title"))
        y1 = _extract_year_int(first.get("year"))
        y2 = _extract_year_int(other.get("year"))
        # Same DOI or high title overlap, yet conflicting year (>2 yrs) or conflicting title for same DOI
        if first.get("doi") and other.get("doi") and first["doi"].lower() == other["doi"].lower():
            if sim < 0.70 or (y1 and y2 and abs(y1 - y2) > 2):
                return True
        elif sim >= 0.85 and y1 and y2 and abs(y1 - y2) > 2:
            return True
    return False


def verify_single_reference(
    ref: dict[str, Any],
    *,
    client: httpx.Client | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Verify one extracted reference against Crossref, OpenAlex, Semantic Scholar, and DOI resolver."""
    now_iso = datetime.now(timezone.utc).isoformat()
    raw_doi = (ref.get("doi") or "").strip().rstrip(".,;")
    cleaned_doi = raw_doi if _DOI_STRICT_RE.match(raw_doi) else None
    title = ref.get("title")
    authors = ref.get("authors")
    year = ref.get("year")

    cache_key = (
        (cleaned_doi or "").lower(),
        _normalize_text(title),
        _normalize_text(authors),
        str(year or ""),
    )
    if use_cache:
        with _CACHE_LOCK:
            cached = _VERIFICATION_CACHE.get(cache_key)
            if cached and (time.monotonic() - cached[0]) < settings.REFERENCE_VERIFY_CACHE_TTL_SECONDS:
                copied = dict(cached[1])
                copied["is_cached"] = True
                return copied

    if not cleaned_doi and (not title or len(title.split()) < 2):
        return {
            "ref_id": ref.get("ref_id"),
            "raw_text": ref.get("raw_text"),
            "extracted_title": title,
            "extracted_authors": authors,
            "extracted_year": year,
            "extracted_doi": raw_doi or None,
            "verification_status": "PARTIALLY_VERIFIED" if authors and year else "NOT_FOUND",
            "matched_record": None,
            "mismatched_fields": [],
            "source_provider": None,
            "source_url": None,
            "doi_resolves": None,
            "explanation": "Reference entry lacks both a valid DOI and a searchable title.",
            "providers_checked": [],
            "is_cached": False,
            "verified_at": now_iso,
        }

    close_client = client is None
    http_client = client or httpx.Client(timeout=settings.REFERENCE_VERIFY_TIMEOUT_SECONDS)

    try:
        all_candidates: list[dict[str, Any]] = []
        providers_checked: list[dict[str, Any]] = []
        any_reachable = False

        for pname, fn in (
            ("Crossref", lambda: _query_crossref(http_client, doi=cleaned_doi, title=title, authors=authors)),
            ("OpenAlex", lambda: _query_openalex(http_client, doi=cleaned_doi, title=title)),
            ("Semantic Scholar", lambda: _query_semantic_scholar(http_client, doi=cleaned_doi, title=title)),
        ):
            cands, reachable, err = fn()
            providers_checked.append({
                "provider": pname,
                "query": cleaned_doi or title,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "reachable": reachable,
                "status": "ok" if reachable else ("disabled" if err == "disabled" else "error"),
                "error": err,
                "hits": len(cands),
            })
            if reachable:
                any_reachable = True
            all_candidates.extend(cands)

        doi_resolves, doi_url = _check_doi_resolver(http_client, cleaned_doi)

        if not any_reachable:
            return {
                "ref_id": ref.get("ref_id"),
                "raw_text": ref.get("raw_text"),
                "extracted_title": title,
                "extracted_authors": authors,
                "extracted_year": year,
                "extracted_doi": cleaned_doi or (raw_doi or None),
                "verification_status": "VERIFICATION_UNAVAILABLE",
                "matched_record": None,
                "mismatched_fields": [],
                "source_provider": None,
                "source_url": None,
                "doi_resolves": doi_resolves,
                "explanation": "External scholarly APIs could not be reached or are disabled.",
                "providers_checked": providers_checked,
                "is_cached": False,
                "verified_at": now_iso,
            }

        if not all_candidates:
            reason = (
                "No matching publication record was found in Crossref, OpenAlex, or Semantic Scholar. "
                "Note: An unindexed, very recent, or regional publication may still be genuine."
            )
            if cleaned_doi and doi_resolves is False:
                reason = f"DOI '{cleaned_doi}' did not resolve and no matching record was found across scholarly sources."
            result = {
                "ref_id": ref.get("ref_id"),
                "raw_text": ref.get("raw_text"),
                "extracted_title": title,
                "extracted_authors": authors,
                "extracted_year": year,
                "extracted_doi": cleaned_doi or (raw_doi or None),
                "verification_status": "NOT_FOUND",
                "matched_record": None,
                "mismatched_fields": [],
                "source_provider": None,
                "source_url": doi_url,
                "doi_resolves": doi_resolves,
                "explanation": reason,
                "providers_checked": providers_checked,
                "is_cached": False,
                "verified_at": now_iso,
            }
            if use_cache:
                with _CACHE_LOCK:
                    _VERIFICATION_CACHE[cache_key] = (time.monotonic(), result)
            return result

        # Stage A/B: Filter non-paper figure/table artifacts and score all discovered candidates
        filtered_candidates = [c for c in all_candidates if not _is_non_paper_artifact(c.get("title"), title)]
        scored_pairs = [(_score_candidate(ref, c), c) for c in filtered_candidates]
        scored_pairs.sort(key=lambda item: item[0]["identity_confidence"], reverse=True)

        # Stage C: Identity Verification ('strong', 'partial', or 'none')
        identity_pairs = [
            (_verify_candidate_identity(ref, sc), sc, c)
            for sc, c in scored_pairs
        ]
        strong_pairs = [(sc, c) for lvl, sc, c in identity_pairs if lvl == "strong"]
        partial_pairs = [(sc, c) for lvl, sc, c in identity_pairs if lvl == "partial"]
        accepted_pairs = strong_pairs or partial_pairs

        top_scores, top_cand = scored_pairs[0] if scored_pairs else (
            {"title_similarity": 0.0, "author_overlap_score": 0.0, "identity_confidence": 0.0, "year_diff": None, "doi_match": False, "venue_similarity": 0.0, "has_cited_authors": False, "has_cand_authors": False},
            None,
        )

        # Stage D & E: Metadata Comparison & Final Status Assignment
        best_cand: dict[str, Any] | None = None
        best_mismatches: list[dict[str, Any]] = []
        final_scores = top_scores
        identity_level = "none"

        if not accepted_pairs:
            status_val = "NOT_FOUND"
            explanation = (
                "No sufficiently relevant publication match was found across Crossref, OpenAlex, or Semantic Scholar. "
                "Note: An unindexed, very recent, or regional publication may still be genuine."
            )
        elif strong_pairs:
            identity_level = "strong"
            best_scores, best_cand = strong_pairs[0]
            final_scores = best_scores
            best_mismatches = _compare_metadata(ref, best_cand, best_scores)

            if _detect_conflicting_records([c for _, c in strong_pairs[:4]]):
                status_val = "CONFLICTING_RECORDS"
                explanation = "Scholarly sources returned conflicting metadata (title or year disagreement) for this verified publication."
            elif best_mismatches:
                status_val = "METADATA_MISMATCH"
                fields_str = ", ".join(m["field"] for m in best_mismatches)
                explanation = f"Verified publication on {best_cand['provider']}, but cited {fields_str} differ(s) from the published record."
            else:
                status_val = "VERIFIED"
                explanation = f"Strong bibliographic match verified via {best_cand['provider']}."
        else:
            identity_level = "partial"
            best_scores, best_cand = partial_pairs[0]
            final_scores = best_scores
            best_mismatches = _compare_metadata(ref, best_cand, best_scores)
            status_val = "PARTIALLY_VERIFIED"
            if not best_scores["has_cand_authors"] or not best_scores["has_cited_authors"]:
                explanation = (
                    f"Exact or near-exact title match found on {best_cand['provider']}, "
                    "but author metadata is incomplete or unavailable for full confirmation. Manual verification recommended."
                )
            else:
                explanation = (
                    f"Credible candidate with matching title found on {best_cand['provider']}, "
                    "but author or year details do not fully align for automatic confirmation. Manual verification recommended."
                )

        cited_year_int = _extract_year_int(year)
        cand_year_int = _extract_year_int(best_cand.get("year")) if best_cand else None
        identity_evidence = {
            "identity_level": identity_level,
            "title_similarity": final_scores["title_similarity"],
            "author_overlap_score": final_scores["author_overlap_score"],
            "doi_match": bool(final_scores.get("doi_match", False)),
            "venue_similarity": final_scores.get("venue_similarity", 0.0),
            "year_comparison": {
                "cited_year": cited_year_int,
                "candidate_year": cand_year_int,
                "year_diff": final_scores.get("year_diff"),
            },
            "author_comparison": {
                "cited_authors": authors,
                "candidate_authors": ", ".join((best_cand.get("authors") or [])[:6]) if best_cand else None,
                "provider_authors_missing": bool(best_cand and not final_scores.get("has_cand_authors")),
            },
            "manual_verification_recommended": status_val in ("PARTIALLY_VERIFIED", "NOT_FOUND", "CONFLICTING_RECORDS", "METADATA_MISMATCH"),
        }

        result = {
            "ref_id": ref.get("ref_id"),
            "raw_text": ref.get("raw_text"),
            "extracted_title": title,
            "extracted_authors": authors,
            "extracted_year": year,
            "extracted_doi": cleaned_doi or (raw_doi or None),
            "verification_status": status_val,
            "matched_record": best_cand,
            "mismatched_fields": best_mismatches,
            "source_provider": best_cand["provider"] if best_cand else None,
            "source_url": (best_cand.get("url") if best_cand else None) or doi_url,
            "doi_resolves": doi_resolves,
            "title_similarity": final_scores["title_similarity"],
            "author_overlap_score": final_scores["author_overlap_score"],
            "identity_confidence": final_scores["identity_confidence"],
            "identity_evidence": identity_evidence,
            "candidate_count": len(all_candidates),
            "top_candidate_preview": (
                {
                    "provider": top_cand.get("provider"),
                    "title": top_cand.get("title"),
                    "authors": (top_cand.get("authors") or [])[:4],
                    "year": top_cand.get("year"),
                    "doi": top_cand.get("doi"),
                }
                if top_cand
                else None
            ),
            "explanation": explanation,
            "providers_checked": providers_checked,
            "is_cached": False,
            "verified_at": now_iso,
        }
        if use_cache:
            with _CACHE_LOCK:
                _VERIFICATION_CACHE[cache_key] = (time.monotonic(), result)
        return result
    finally:
        if close_client:
            http_client.close()


def verify_all_references(
    parsed_refs: list[dict[str, Any]],
    *,
    client: httpx.Client | None = None,
    use_cache: bool = True,
    max_workers: int = 3,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Attempt verification for EVERY extracted reference with bounded concurrency and compute summary counts."""
    counts: dict[str, int] = {status: 0 for status in VERIFICATION_STATUSES}
    counts["total_references"] = len(parsed_refs)
    if not parsed_refs:
        return [], counts

    if client is not None or len(parsed_refs) <= 1 or max_workers <= 1:
        results: list[dict[str, Any]] = []
        close_client = client is None
        http_client = client or httpx.Client(timeout=settings.REFERENCE_VERIFY_TIMEOUT_SECONDS)
        try:
            for ref in parsed_refs:
                res = verify_single_reference(ref, client=http_client, use_cache=use_cache)
                results.append(res)
        finally:
            if close_client:
                http_client.close()
    else:
        def _worker(ref_item: dict[str, Any]) -> dict[str, Any]:
            with httpx.Client(timeout=settings.REFERENCE_VERIFY_TIMEOUT_SECONDS) as worker_client:
                return verify_single_reference(ref_item, client=worker_client, use_cache=use_cache)

        workers = min(max_workers, len(parsed_refs))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(_worker, parsed_refs))

    for res in results:
        st = res["verification_status"]
        if st in counts:
            counts[st] += 1

    return results, counts
