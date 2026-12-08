import re
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import settings

_DOI_STRICT_RE = re.compile(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$")


def verify_doi_with_crossref(
    doi: str | None,
    *,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """
    Optionally verify a DOI against the Crossref REST API.

    Returns a structured verification record and never fabricates metadata.
    """
    if not doi:
        return {
            "verification_status": "not_externally_verified",
            "reason": "No DOI extracted from reference entry.",
            "external_title": None,
        }

    cleaned_doi = doi.strip().rstrip(".,;")
    if not _DOI_STRICT_RE.match(cleaned_doi):
        return {
            "verification_status": "not_externally_verified",
            "reason": "Extracted string is not a valid DOI format.",
            "external_title": None,
        }

    if not settings.CROSSREF_ENABLED:
        return {
            "verification_status": "not_externally_verified",
            "reason": "External Crossref verification is disabled.",
            "external_title": None,
        }

    base_url = settings.CROSSREF_BASE_URL.rstrip("/")
    url = f"{base_url}/works/{quote(cleaned_doi, safe='/')}"
    ua = "PaperReadyAI/0.3"
    if settings.CROSSREF_MAILTO:
        ua = f"{ua} (mailto:{settings.CROSSREF_MAILTO})"

    close_client = client is None
    http_client = client or httpx.Client(timeout=settings.CROSSREF_TIMEOUT_SECONDS)

    try:
        response = http_client.get(url, headers={"User-Agent": ua})
        if response.status_code == 200:
            data = response.json()
            message = data.get("message", {})
            titles = message.get("title") or []
            ext_title = titles[0] if isinstance(titles, list) and titles else None
            return {
                "verification_status": "verified_externally",
                "reason": "DOI resolved via Crossref.",
                "external_title": ext_title,
            }
        if response.status_code == 404:
            return {
                "verification_status": "not_externally_verified",
                "reason": "DOI not found in Crossref (HTTP 404).",
                "external_title": None,
            }
        return {
            "verification_status": "verification_unavailable",
            "reason": f"Crossref returned HTTP {response.status_code}.",
            "external_title": None,
        }
    except (httpx.TimeoutException, httpx.HTTPError, ValueError) as exc:
        return {
            "verification_status": "verification_unavailable",
            "reason": f"Crossref request failed ({exc.__class__.__name__}).",
            "external_title": None,
        }
    finally:
        if close_client:
            http_client.close()
