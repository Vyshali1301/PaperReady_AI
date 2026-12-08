from dataclasses import dataclass
import ipaddress
import socket
from typing import Callable
from urllib.parse import urlsplit, urlunsplit

from fastapi import status

from app.core.exceptions import AppError

ALLOWED_SCHEMES = {"http", "https"}
BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain"}
BLOCKED_SUFFIXES = (".localhost", ".local", ".internal")

ResolverFn = Callable[[str, int], list[str]]


@dataclass(frozen=True)
class ValidatedUrlTarget:
    """Validated public HTTP(S) target with resolved IP for pinned connection."""

    url: str
    scheme: str
    hostname: str
    port: int
    resolved_ip: str
    all_resolved_ips: tuple[str, ...]
    canonical_key: str


def _unwrap_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        return ip_obj.ipv4_mapped
    return ip_obj


def is_public_ip(ip_str: str) -> bool:
    """Return True only if ip_str is a globally routable public IP address."""
    try:
        parsed = ipaddress.ip_address(ip_str.strip())
    except ValueError:
        return False

    ip_obj = _unwrap_ip(parsed)
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return False
    return bool(ip_obj.is_global)


def default_dns_resolver(hostname: str, port: int) -> list[str]:
    """Resolve hostname to a deduplicated list of IP address strings."""
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise AppError(
            f"Unable to resolve conference host '{hostname}'.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="dns_resolution_failed",
        ) from exc

    ips: list[str] = []
    for _family, _type, _proto, _canon, sockaddr in infos:
        ip_str = sockaddr[0].split("%")[0]
        if ip_str not in ips:
            ips.append(ip_str)
    if not ips:
        raise AppError(
            f"No IP addresses resolved for host '{hostname}'.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="dns_resolution_failed",
        )
    return ips


def canonicalize_url_key(url: str) -> str:
    """Build a normalized URL key for duplicate conference detection."""
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    path = parts.path.rstrip("/") or "/"
    return f"{scheme}://{host}{path}"


def validate_public_http_url(
    raw_url: str,
    *,
    resolver: ResolverFn | None = None,
) -> ValidatedUrlTarget:
    """
    Validate a conference URL for SSRF safety and resolve its public IP(s).

    Rejects non-HTTP(S) schemes, credentials in URLs, localhost/internal names,
    and any hostname resolving to private, loopback, link-local, metadata,
    multicast, reserved, or unspecified IP addresses.
    """
    cleaned = (raw_url or "").strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        raise AppError(
            "Invalid conference URL.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_url",
        )

    parts = urlsplit(cleaned)
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise AppError(
            "Only http:// and https:// URLs are permitted.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="unsupported_url_scheme",
        )

    if parts.username is not None or parts.password is not None:
        raise AppError(
            "URLs with embedded credentials are not permitted.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="unsafe_url_credentials",
        )

    hostname = (parts.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise AppError(
            "URL must include a valid hostname.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_url",
        )

    if hostname in BLOCKED_HOSTNAMES or any(hostname.endswith(sfx) for sfx in BLOCKED_SUFFIXES):
        raise AppError(
            "Local or internal hostnames are not permitted.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="ssrf_blocked_host",
        )

    port = parts.port or (443 if scheme == "https" else 80)

    # Check literal IP directly before DNS resolution
    try:
        ipaddress.ip_address(hostname)
        is_literal_ip = True
    except ValueError:
        is_literal_ip = False

    if is_literal_ip:
        if not is_public_ip(hostname):
            raise AppError(
                "Target IP address is in a blocked private, loopback, link-local, or reserved range.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="ssrf_blocked_ip",
            )
        resolved_ips = [hostname]
    else:
        resolve_fn = resolver or default_dns_resolver
        resolved_ips = resolve_fn(hostname, port)
        for ip_str in resolved_ips:
            if not is_public_ip(ip_str):
                raise AppError(
                    "Target hostname resolved to a blocked private, loopback, link-local, or reserved IP.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code="ssrf_blocked_ip",
                )

    normalized_url = urlunsplit((scheme, parts.netloc, parts.path or "/", parts.query, ""))
    return ValidatedUrlTarget(
        url=normalized_url,
        scheme=scheme,
        hostname=hostname,
        port=port,
        resolved_ip=resolved_ips[0],
        all_resolved_ips=tuple(resolved_ips),
        canonical_key=canonicalize_url_key(normalized_url),
    )
