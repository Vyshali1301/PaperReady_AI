from dataclasses import dataclass
from datetime import datetime, timezone
import ssl
from typing import Iterable
from urllib.parse import urljoin

import httpcore
import httpx
from fastapi import status

from app.core.config import settings
from app.core.exceptions import AppError
from app.modules.conference.url_security import ResolverFn, validate_public_http_url

ALLOWED_HTML_CONTENT_TYPES = {"text/html", "application/xhtml+xml"}


@dataclass(frozen=True)
class FetchedPage:
    """Result of a safely fetched conference web page."""

    requested_url: str
    final_url: str
    http_status: int
    content_type: str
    html: str
    retrieved_at: datetime


class PinnedIPSyncBackend(httpcore.SyncBackend):
    """
    Network backend that pins TCP connections to a pre-validated public IP
    to mitigate DNS rebinding while preserving original TLS SNI and Host checks.
    """

    def __init__(self, resolved_ip: str) -> None:
        super().__init__()
        self.resolved_ip = resolved_ip

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[httpcore._backends.base.SOCKET_OPTION] | None = None,
    ) -> httpcore.NetworkStream:
        return super().connect_tcp(
            self.resolved_ip,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )


def build_pinned_transport(resolved_ip: str) -> httpx.HTTPTransport:
    """Build an httpx.HTTPTransport using PinnedIPSyncBackend and strict TLS verification."""
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = True
    ssl_ctx.verify_mode = ssl.CERT_REQUIRED

    transport = httpx.HTTPTransport(verify=ssl_ctx)
    transport._pool = httpcore.ConnectionPool(
        ssl_context=ssl_ctx,
        network_backend=PinnedIPSyncBackend(resolved_ip),
    )
    return transport


def fetch_conference_page(
    url: str,
    *,
    resolver: ResolverFn | None = None,
    custom_client: httpx.Client | None = None,
    max_redirects: int | None = None,
    max_bytes: int | None = None,
    timeout_seconds: float | None = None,
) -> FetchedPage:
    """
    Safely fetch an HTML conference page with SSRF, DNS-rebinding, redirect,
    content-type, timeout, and response-size protections.
    """
    redirect_limit = settings.CONFERENCE_MAX_REDIRECTS if max_redirects is None else max_redirects
    size_limit = settings.CONFERENCE_MAX_RESPONSE_BYTES if max_bytes is None else max_bytes
    timeout = settings.CONFERENCE_FETCH_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds

    current_url = url
    headers = {
        "User-Agent": "PaperReadyAI-ConferenceFetcher/0.4 (+academic-pre-submission-check)",
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1",
    }

    for hop in range(redirect_limit + 1):
        target = validate_public_http_url(current_url, resolver=resolver)

        if custom_client is not None:
            response_ctx = custom_client.stream(
                "GET",
                target.url,
                headers=headers,
                follow_redirects=False,
                timeout=timeout,
            )
            client_to_close = None
        else:
            transport = build_pinned_transport(target.resolved_ip)
            pinned_client = httpx.Client(
                transport=transport,
                trust_env=False,
                follow_redirects=False,
                timeout=timeout,
            )
            response_ctx = pinned_client.stream(
                "GET",
                target.url,
                headers=headers,
            )
            client_to_close = pinned_client

        try:
            with response_ctx as resp:
                if 300 <= resp.status_code < 400:
                    location = resp.headers.get("location")
                    if not location:
                        raise AppError(
                            "Redirect response missing Location header.",
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            code="invalid_redirect",
                        )
                    if hop >= redirect_limit:
                        raise AppError(
                            f"Exceeded maximum redirect limit ({redirect_limit}).",
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            code="too_many_redirects",
                        )
                    current_url = urljoin(target.url, location.strip())
                    continue

                if resp.status_code >= 400:
                    raise AppError(
                        f"Conference source returned HTTP {resp.status_code}.",
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        code="upstream_http_error",
                    )

                raw_ct = resp.headers.get("content-type", "")
                media_type = raw_ct.split(";")[0].strip().lower()
                if media_type not in ALLOWED_HTML_CONTENT_TYPES:
                    raise AppError(
                        f"Unsupported content type '{media_type or 'unknown'}'; only HTML pages are supported.",
                        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                        code="unsupported_content_type",
                    )

                content_len = resp.headers.get("content-length")
                if content_len and content_len.isdigit() and int(content_len) > size_limit:
                    raise AppError(
                        f"Response size exceeds limit of {size_limit} bytes.",
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        code="response_too_large",
                    )

                chunks: list[bytes] = []
                total = 0
                for chunk in resp.iter_bytes():
                    total += len(chunk)
                    if total > size_limit:
                        raise AppError(
                            f"Response body exceeded size limit of {size_limit} bytes.",
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            code="response_too_large",
                        )
                    chunks.append(chunk)

                raw_body = b"".join(chunks)
                encoding = resp.encoding or "utf-8"
                html = raw_body.decode(encoding, errors="replace")

                return FetchedPage(
                    requested_url=url,
                    final_url=target.url,
                    http_status=resp.status_code,
                    content_type=media_type,
                    html=html,
                    retrieved_at=datetime.now(timezone.utc),
                )
        except httpx.TimeoutException as exc:
            raise AppError(
                "Timed out while retrieving conference page.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                code="fetch_timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                f"Network error while retrieving conference page ({exc.__class__.__name__}).",
                status_code=status.HTTP_502_BAD_GATEWAY,
                code="fetch_network_error",
            ) from exc
        finally:
            if client_to_close is not None:
                client_to_close.close()

    raise AppError(
        "Failed to retrieve conference page.",
        status_code=status.HTTP_502_BAD_GATEWAY,
        code="fetch_failed",
    )
