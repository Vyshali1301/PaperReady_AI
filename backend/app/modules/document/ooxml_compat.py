from dataclasses import dataclass
import enum
import io
import zipfile

from lxml import etree

from app.core.config import settings

REQUIRED_PACKAGE_ENTRIES = {"[Content_Types].xml", "_rels/.rels", "word/document.xml"}
MAX_COMPRESSION_RATIO = 100
RATIO_CHECK_MIN_UNCOMPRESSED_BYTES = 1024 * 1024  # 1 MB

STRICT_WORDPROCESSING_NS = "http://purl.oclc.org/ooxml/wordprocessingml/main"
STRICT_RELS_PREFIX = "http://purl.oclc.org/ooxml/officeDocument/relationships"
TRANSITIONAL_RELS_PREFIX = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

# Explicit ISO/IEC 29500 Strict -> Transitional URI mapping
STRICT_TO_TRANSITIONAL_URIS: dict[str, str] = {
    "http://purl.oclc.org/ooxml/wordprocessingml/main": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "http://purl.oclc.org/ooxml/officeDocument/relationships": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "http://purl.oclc.org/ooxml/drawingml/main": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "http://purl.oclc.org/ooxml/drawingml/picture": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "http://purl.oclc.org/ooxml/drawingml/wordprocessingDrawing": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "http://purl.oclc.org/ooxml/drawingml/chart": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "http://purl.oclc.org/ooxml/drawingml/diagram": "http://schemas.openxmlformats.org/drawingml/2006/diagram",
    "http://purl.oclc.org/ooxml/drawingml/lockedCanvas": "http://schemas.openxmlformats.org/drawingml/2006/lockedCanvas",
    "http://purl.oclc.org/ooxml/drawingml/compatibility": "http://schemas.openxmlformats.org/drawingml/2006/compatibility",
    "http://purl.oclc.org/ooxml/officeDocument/math": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "http://purl.oclc.org/ooxml/officeDocument/extendedProperties": "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties",
    "http://purl.oclc.org/ooxml/officeDocument/customProperties": "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties",
    "http://purl.oclc.org/ooxml/officeDocument/docPropsVTypes": "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes",
    "http://purl.oclc.org/ooxml/officeDocument/customXml": "http://schemas.openxmlformats.org/officeDocument/2006/customXml",
    "http://purl.oclc.org/ooxml/officeDocument/bibliography": "http://schemas.openxmlformats.org/officeDocument/2006/bibliography",
    "http://purl.oclc.org/ooxml/officeDocument/characteristics": "http://schemas.openxmlformats.org/officeDocument/2006/characteristics",
    "http://purl.oclc.org/ooxml/schemaLibrary/main": "http://schemas.openxmlformats.org/schemaLibrary/2006/main",
}


class OoxmlFormat(str, enum.Enum):
    """Detected OOXML conformance variant."""

    TRANSITIONAL = "transitional"
    STRICT = "strict"


class OoxmlPackageError(ValueError):
    """Raised when a DOCX ZIP package is malformed, unsafe, or cannot be normalized."""


@dataclass(frozen=True)
class NormalizedDocxPackage:
    """In-memory processing-ready DOCX package bytes plus detection metadata."""

    raw_bytes: bytes
    ooxml_format: OoxmlFormat
    normalized: bool
    mapped_uris: tuple[str, ...]


def _is_suspicious_member_name(name: str) -> bool:
    if not name or name.startswith(("/", "\\")):
        return True
    if ":" in name.split("/")[0]:
        return True
    parts = name.replace("\\", "/").split("/")
    return any(part == ".." for part in parts)


def map_ooxml_uri(uri: str) -> str:
    """Map a Strict OOXML namespace or relationship URI to its Transitional equivalent."""
    if uri in STRICT_TO_TRANSITIONAL_URIS:
        return STRICT_TO_TRANSITIONAL_URIS[uri]
    if uri.startswith(f"{STRICT_RELS_PREFIX}/"):
        suffix = uri[len(STRICT_RELS_PREFIX) :]
        return f"{TRANSITIONAL_RELS_PREFIX}{suffix}"
    return uri


def _safe_xml_parser() -> etree.XMLParser:
    return etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)


def _detect_strict_ooxml(zf: zipfile.ZipFile) -> bool:
    """
    Detect Strict OOXML strictly from package relationship Type attributes in
    _rels/.rels or root XML namespace declarations in word/document.xml.
    """
    parser = _safe_xml_parser()

    rels_bytes = zf.read("_rels/.rels")
    rels_root = etree.fromstring(rels_bytes, parser=parser)
    for rel in rels_root:
        rel_type = rel.get("Type", "")
        if rel_type == STRICT_RELS_PREFIX or rel_type.startswith(f"{STRICT_RELS_PREFIX}/"):
            return True

    doc_bytes = zf.read("word/document.xml")
    doc_root = etree.fromstring(doc_bytes, parser=parser)
    for ns_uri in doc_root.nsmap.values():
        if ns_uri == STRICT_WORDPROCESSING_NS or ns_uri in STRICT_TO_TRANSITIONAL_URIS:
            return True

    return False


def _rewrite_qname(name: str, mapped_uris: set[str]) -> str:
    if name.startswith("{"):
        end_idx = name.find("}")
        if end_idx != -1:
            ns = name[1:end_idx]
            local = name[end_idx + 1 :]
            new_ns = map_ooxml_uri(ns)
            if new_ns != ns:
                mapped_uris.add(ns)
                return f"{{{new_ns}}}{local}"
    return name


def _rebuild_element_with_mapped_ns(
    elem: etree._Element,
    *,
    parent_nsmap: dict[str | None, str],
    mapped_uris: set[str],
    is_root: bool,
) -> etree._Element:
    """Recursively rebuild an XML element with mapped namespace URIs without touching text."""
    new_nsmap: dict[str | None, str] = {}
    for prefix, uri in elem.nsmap.items():
        new_uri = map_ooxml_uri(uri)
        if new_uri != uri:
            mapped_uris.add(uri)
        if parent_nsmap.get(prefix) != new_uri:
            new_nsmap[prefix] = new_uri

    new_tag = _rewrite_qname(elem.tag, mapped_uris)
    new_el = etree.Element(new_tag, nsmap=new_nsmap or None)

    for attr_k, attr_v in elem.attrib.items():
        if is_root and attr_k == "conformance" and attr_v == "strict":
            continue
        new_k = _rewrite_qname(attr_k, mapped_uris)
        new_el.set(new_k, attr_v)

    new_el.text = elem.text
    new_el.tail = elem.tail

    effective_nsmap = {**parent_nsmap, **new_nsmap}
    for child in elem:
        if isinstance(child.tag, str):
            new_el.append(
                _rebuild_element_with_mapped_ns(
                    child,
                    parent_nsmap=effective_nsmap,
                    mapped_uris=mapped_uris,
                    is_root=False,
                )
            )
        else:
            # Preserve XML comments / processing instructions verbatim
            new_el.append(child)
    return new_el


def _normalize_xml_or_rels_bytes(
    entry_name: str,
    entry_bytes: bytes,
    mapped_uris: set[str],
) -> bytes:
    parser = _safe_xml_parser()
    try:
        root = etree.fromstring(entry_bytes, parser=parser)
    except etree.XMLSyntaxError as exc:
        raise OoxmlPackageError(f"Malformed XML in DOCX entry '{entry_name}': {exc}") from exc

    if entry_name.endswith(".rels"):
        changed = False
        for rel in root:
            rel_type = rel.get("Type")
            if rel_type:
                mapped = map_ooxml_uri(rel_type)
                if mapped != rel_type:
                    mapped_uris.add(rel_type)
                    rel.set("Type", mapped)
                    changed = True
        if not changed:
            return entry_bytes
        return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    rebuilt = _rebuild_element_with_mapped_ns(
        root,
        parent_nsmap={},
        mapped_uris=mapped_uris,
        is_root=True,
    )
    return etree.tostring(rebuilt, xml_declaration=True, encoding="UTF-8", standalone=True)


def prepare_docx_for_processing(raw_bytes: bytes) -> NormalizedDocxPackage:
    """
    Safely validate a DOCX ZIP archive and normalize Strict OOXML packages in memory
    to Transitional OOXML for python-docx compatibility.

    Transitional OOXML packages are returned unmodified on the fast path.
    Never modifies the caller's bytes or touches disk.
    """
    if not raw_bytes:
        raise OoxmlPackageError("Empty DOCX payload.")

    buf = io.BytesIO(raw_bytes)
    if not zipfile.is_zipfile(buf):
        raise OoxmlPackageError("Payload is not a valid ZIP/DOCX archive.")

    buf.seek(0)
    max_uncompressed = settings.MAX_DOCX_UNCOMPRESSED_SIZE_MB * 1024 * 1024

    try:
        with zipfile.ZipFile(buf, "r") as zf:
            infos = zf.infolist()
            if len(infos) > settings.MAX_DOCX_ARCHIVE_FILES:
                raise OoxmlPackageError("DOCX archive exceeds maximum allowed entry count.")

            seen_names: set[str] = set()
            total_uncompressed = 0
            for info in infos:
                if _is_suspicious_member_name(info.filename):
                    raise OoxmlPackageError(f"Unsafe ZIP entry path '{info.filename}'.")
                if info.filename in seen_names:
                    raise OoxmlPackageError(f"Duplicate ZIP entry '{info.filename}'.")
                seen_names.add(info.filename)

                if info.flag_bits & 0x1:
                    raise OoxmlPackageError("Encrypted DOCX archives are not supported.")
                if (
                    info.file_size >= RATIO_CHECK_MIN_UNCOMPRESSED_BYTES
                    and info.compress_size > 0
                    and (info.file_size / info.compress_size) > MAX_COMPRESSION_RATIO
                ):
                    raise OoxmlPackageError("DOCX archive failed compression ratio safety check.")
                total_uncompressed += info.file_size
                if total_uncompressed > max_uncompressed:
                    raise OoxmlPackageError("DOCX archive exceeds maximum uncompressed size limit.")

            missing = REQUIRED_PACKAGE_ENTRIES - seen_names
            if missing:
                raise OoxmlPackageError(
                    f"DOCX archive is missing required package part(s): {', '.join(sorted(missing))}."
                )

            try:
                is_strict = _detect_strict_ooxml(zf)
            except etree.XMLSyntaxError as exc:
                raise OoxmlPackageError(f"Malformed core XML in DOCX package: {exc}") from exc

            if not is_strict:
                return NormalizedDocxPackage(
                    raw_bytes=raw_bytes,
                    ooxml_format=OoxmlFormat.TRANSITIONAL,
                    normalized=False,
                    mapped_uris=(),
                )

            mapped_uris: set[str] = set()
            out_buf = io.BytesIO()
            with zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as out_zf:
                for info in infos:
                    entry_bytes = zf.read(info.filename)
                    if info.filename.endswith((".xml", ".rels")):
                        entry_bytes = _normalize_xml_or_rels_bytes(
                            info.filename,
                            entry_bytes,
                            mapped_uris,
                        )
                    out_zf.writestr(info.filename, entry_bytes)

            return NormalizedDocxPackage(
                raw_bytes=out_buf.getvalue(),
                ooxml_format=OoxmlFormat.STRICT,
                normalized=True,
                mapped_uris=tuple(sorted(mapped_uris)),
            )
    except OoxmlPackageError:
        raise
    except (zipfile.BadZipFile, OSError, KeyError) as exc:
        raise OoxmlPackageError(f"Invalid or corrupted DOCX archive: {exc}") from exc
