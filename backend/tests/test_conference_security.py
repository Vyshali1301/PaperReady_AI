import ssl
from unittest.mock import patch

import httpx
import pytest

from app.core.exceptions import AppError
from app.modules.conference.fetcher import PinnedIPSyncBackend, build_pinned_transport, fetch_conference_page
from app.modules.conference.url_security import validate_public_http_url


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://localhost/cfp",
        "http://127.0.0.1:8000/cfp",
        "http://[::1]/cfp",
        "http://10.0.0.5/cfp",
        "http://172.16.10.1/cfp",
        "http://192.168.1.1/cfp",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::ffff:127.0.0.1]/cfp",
        "file:///etc/passwd",
        "ftp://example.com/cfp.html",
        "https://user:secret@example.com/cfp",
        "not a valid url",
    ],
)
def test_validate_public_http_url_rejects_unsafe_urls(bad_url: str) -> None:
    with pytest.raises(AppError):
        validate_public_http_url(bad_url)


def test_validate_public_http_url_rejects_dns_rebinding_to_private_ip() -> None:
    def evil_resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34", "10.0.0.1"]

    with pytest.raises(AppError) as exc_info:
        validate_public_http_url("https://conf.example.org/cfp", resolver=evil_resolver)
    assert exc_info.value.code == "ssrf_blocked_ip"


def test_validate_public_http_url_accepts_public_ip() -> None:
    def public_resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34"]

    target = validate_public_http_url("https://conf.example.org/cfp", resolver=public_resolver)
    assert target.resolved_ip == "93.184.216.34"
    assert target.hostname == "conf.example.org"


def test_pinned_ip_backend_and_tls_context_preserve_sni_and_hostname_checks() -> None:
    backend = PinnedIPSyncBackend("93.184.216.34")
    with patch.object(backend.__class__.__bases__[0], "connect_tcp", return_value="STREAM") as mock_connect:
        stream = backend.connect_tcp("conf.example.org", 443, timeout=5.0)
        assert stream == "STREAM"
        # Must connect TCP to resolved_ip, NOT hostname
        assert mock_connect.call_args.args[0] == "93.184.216.34"
        assert mock_connect.call_args.args[1] == 443

    transport = build_pinned_transport("93.184.216.34")
    ssl_ctx = transport._pool._ssl_context
    assert ssl_ctx.check_hostname is True
    assert ssl_ctx.verify_mode == ssl.CERT_REQUIRED
    transport.close()


def test_fetch_conference_page_rejects_redirect_to_internal_ip() -> None:
    def resolver(host: str, _port: int) -> list[str]:
        if host == "conf.example.org":
            return ["93.184.216.34"]
        return ["127.0.0.1"]

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/admin"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AppError) as exc_info:
            fetch_conference_page("https://conf.example.org/cfp", resolver=resolver, custom_client=client)
        assert exc_info.value.code == "ssrf_blocked_ip"


def test_fetch_conference_page_rejects_too_many_redirects_and_bad_content_type_and_oversize() -> None:
    def resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34"]

    # 1. Too many redirects
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(302, headers={"Location": "https://conf.example.org/loop"})
        )
    ) as client:
        with pytest.raises(AppError) as exc_info:
            fetch_conference_page(
                "https://conf.example.org/cfp",
                resolver=resolver,
                custom_client=client,
                max_redirects=2,
            )
        assert exc_info.value.code == "too_many_redirects"

    # 2. Unsupported content type
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=b"%PDF-1.4")
        )
    ) as client:
        with pytest.raises(AppError) as exc_info:
            fetch_conference_page("https://conf.example.org/cfp", resolver=resolver, custom_client=client)
        assert exc_info.value.code == "unsupported_content_type"

    # 3. Oversized response
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                content=b"<html>" + b"a" * 500 + b"</html>",
            )
        )
    ) as client:
        with pytest.raises(AppError) as exc_info:
            fetch_conference_page(
                "https://conf.example.org/cfp",
                resolver=resolver,
                custom_client=client,
                max_bytes=100,
            )
        assert exc_info.value.code == "response_too_large"
