import io
import zipfile
from datetime import datetime, timezone
from typing import Any

import httpx
from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.ns import qn

from app.core.config import settings
from app.core.exceptions import AppError
from app.modules.conference.fetcher import build_pinned_transport
from app.modules.conference.url_security import ResolverFn, validate_public_http_url
from app.modules.document.ooxml_compat import OoxmlPackageError, prepare_docx_for_processing

_EMU_PER_INCH = 914400.0
_TWIPS_PER_INCH = 1440.0


def _emu_to_inches(emu: int | None) -> float | None:
    if emu is None:
        return None
    return round(float(emu) / _EMU_PER_INCH, 2)


def _classify_paper_size(width_in: float | None, height_in: float | None) -> str | None:
    if width_in is None or height_in is None:
        return None
    # US Letter: 8.5 x 11.0 in (tolerance 0.15 in)
    if abs(width_in - 8.5) <= 0.15 and abs(height_in - 11.0) <= 0.15:
        return "US Letter"
    # A4: 8.27 x 11.69 in (tolerance 0.15 in)
    if abs(width_in - 8.27) <= 0.15 and abs(height_in - 11.69) <= 0.15:
        return "A4"
    return f"{width_in}x{height_in} in"


def inspect_docx_template_bytes(
    raw_bytes: bytes,
    *,
    source_url: str,
    source_title: str | None,
    retrieved_at: datetime,
    extraction_method: str = "official_template_inspector",
) -> tuple[list[dict[str, Any]], list[str]]:
    """Inspect a DOCX/DOTX template in memory and emit structured formatting requirement candidates."""
    limitations: list[str] = []
    try:
        pkg = prepare_docx_for_processing(raw_bytes)
        doc = Document(io.BytesIO(pkg.raw_bytes))
    except (OoxmlPackageError, PackageNotFoundError, zipfile.BadZipFile, ValueError, KeyError) as exc:
        limitations.append(f"Official template '{source_title or source_url}' could not be parsed as DOCX: {exc}")
        return [], limitations

    candidates: list[dict[str, Any]] = []

    def _add(key: str, raw_text: str, norm: dict[str, Any], unit: str | None = None) -> None:
        candidates.append(
            {
                "category": "formatting",
                "requirement_key": key,
                "raw_text": raw_text,
                "normalized_value": norm,
                "unit": unit,
                "conditions": "Extracted from official DOCX template",
                "verification_status": "VERIFIED",
                "source_url": source_url,
                "source_page_title": source_title or "Official DOCX Template",
                "retrieved_at": retrieved_at,
                "supporting_excerpt": raw_text[:500],
                "extraction_method": extraction_method,
                "notes": "Extracted directly from official conference DOCX template.",
            }
        )

    if doc.sections:
        sec = doc.sections[0]
        w_in = _emu_to_inches(sec.page_width)
        h_in = _emu_to_inches(sec.page_height)
        paper_size = _classify_paper_size(w_in, h_in)
        if paper_size:
            _add(
                "paper_size",
                f"Template paper size: {paper_size} ({w_in} x {h_in} in)",
                {"paper_size": paper_size, "width_in": w_in, "height_in": h_in},
            )

        margins = {
            "top_in": _emu_to_inches(sec.top_margin),
            "bottom_in": _emu_to_inches(sec.bottom_margin),
            "left_in": _emu_to_inches(sec.left_margin),
            "right_in": _emu_to_inches(sec.right_margin),
        }
        if any(v is not None for v in margins.values()):
            _add(
                "page_margins",
                f"Template margins (in): top={margins['top_in']}, bottom={margins['bottom_in']}, left={margins['left_in']}, right={margins['right_in']}",
                margins,
                unit="in",
            )

        cols_el = sec._sectPr.find(qn("w:cols"))
        col_num = 1
        col_space_in: float | None = None
        if cols_el is not None:
            num_attr = cols_el.get(qn("w:num"))
            if num_attr and num_attr.isdigit():
                col_num = int(num_attr)
            space_attr = cols_el.get(qn("w:space"))
            if space_attr and space_attr.isdigit():
                col_space_in = round(int(space_attr) / _TWIPS_PER_INCH, 2)
        layout = "double-column" if col_num >= 2 else "single-column"
        _add(
            "column_layout",
            f"Template column layout: {layout} ({col_num} column(s))",
            {"column_layout": layout, "column_count": col_num, "column_spacing_in": col_space_in},
        )

    normal_style = doc.styles["Normal"] if "Normal" in doc.styles else None
    font_name: str | None = None
    font_size_pt: float | None = None
    line_spacing: float | None = None

    if normal_style is not None:
        if normal_style.font is not None:
            font_name = normal_style.font.name
            if normal_style.font.size is not None:
                font_size_pt = round(float(normal_style.font.size.pt), 1)
        if normal_style.paragraph_format is not None and normal_style.paragraph_format.line_spacing is not None:
            ls_val = normal_style.paragraph_format.line_spacing
            if isinstance(ls_val, (int, float)):
                line_spacing = round(float(ls_val), 2)

    if font_name:
        _add("font_family", f"Template Normal font family: {font_name}", {"font_family": font_name})
    if font_size_pt:
        _add("font_size", f"Template Normal font size: {font_size_pt} pt", {"font_size": font_size_pt}, unit="pt")
    if line_spacing:
        _add("line_spacing", f"Template Normal line spacing: {line_spacing}", {"line_spacing": line_spacing})

    if not candidates:
        limitations.append("Official DOCX template was opened but contained no explicit section or Normal style dimensions.")
    return candidates, limitations


def fetch_and_inspect_template_url(
    url: str,
    *,
    label: str | None = None,
    resolver: ResolverFn | None = None,
    custom_client: httpx.Client | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Safely download and inspect a remote .docx/.dotx official conference template."""
    limitations: list[str] = []
    lowered_path = url.split("?")[0].lower()
    if not lowered_path.endswith((".docx", ".dotx")):
        limitations.append(f"Template '{url}' is not a DOCX/DOTX file; automatic template layout inspection currently supports DOCX/DOTX templates.")
        return [], limitations

    try:
        validated = validate_public_http_url(url, resolver=resolver)
    except AppError as exc:
        limitations.append(f"Skipped template '{url}': {exc.message}")
        return [], limitations

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    close_client = custom_client is None
    if custom_client is not None:
        client = custom_client
    else:
        transport = build_pinned_transport(validated.resolved_ip)
        client = httpx.Client(
            transport=transport,
            timeout=settings.CONFERENCE_FETCH_TIMEOUT_SECONDS,
            follow_redirects=False,
            trust_env=False,
        )

    try:
        resp = client.get(validated.url, headers={"User-Agent": "PaperReadyAI/1.0"})
        if resp.status_code >= 400:
            limitations.append(f"Official template '{url}' returned HTTP {resp.status_code}.")
            return [], limitations
        if len(resp.content) > max_bytes:
            limitations.append(f"Official template '{url}' exceeded size limit ({settings.MAX_UPLOAD_SIZE_MB} MB).")
            return [], limitations
        return inspect_docx_template_bytes(
            resp.content,
            source_url=validated.url,
            source_title=label or "Official Conference Template",
            retrieved_at=datetime.now(timezone.utc),
        )
    except (httpx.TimeoutException, httpx.HTTPError) as exc:
        limitations.append(f"Could not download official template '{url}': {exc.__class__.__name__}.")
        return [], limitations
    finally:
        if close_client:
            client.close()
