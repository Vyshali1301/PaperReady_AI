import re
from datetime import datetime
from typing import Any

from app.modules.conference.html_parser import ParsedConferencePage

_UNCERTAIN_HEDGE_RE = re.compile(r"\b(approximately|around|roughly|about|typically|usually)\b", re.I)

_MAX_PAGES_RE = re.compile(
    r"\b(?:up\s+to|maximum(?:\s+of)?|at\s+most|no\s+more\s+than|limit\s+of|not\s+exceed)\s+(\d{1,2})\s+pages?\b",
    re.I,
)
_EXACT_OR_RANGE_PAGES_RE = re.compile(
    r"\b(\d{1,2})\s*(?:[-–—to]+\s*(\d{1,2}))?\s+pages?\b",
    re.I,
)
_PAPER_SIZE_RE = re.compile(r"\b(US\s+Letter|Letter\s+size|A4)\b", re.I)
_FONT_FAMILY_RE = re.compile(r"\b(Times\s+New\s+Roman|Arial|Helvetica|Computer\s+Modern|Calibri)\b", re.I)
_FONT_SIZE_RE = re.compile(r"\b(\d{1,2}(?:\.\d+)?)\s*(?:pt|point)\s+(?:font|type|size)?\b", re.I)
_COLUMN_RE = re.compile(r"\b(two[\s-]+column|double[\s-]+column|single[\s-]+column|one[\s-]+column)\b", re.I)
_ABSTRACT_WORDS_RE = re.compile(r"\babstract\b[^.]{0,60}?\b(\d{2,4})\s+words\b", re.I)
_PAPER_WORD_LIMIT_RE = re.compile(
    r"\b(?:full\s+paper|manuscript|submission|paper)?\s*(?:word\s+limit|maximum\s+of|up\s+to|no\s+more\s+than|at\s+most)\s+(\d{3,5}(?:,\d{3})?)\s+words\b",
    re.I,
)
_LINE_SPACING_RE = re.compile(
    r"\b(single[\s-]+spaced?|double[\s-]+spaced?|1\.5[\s-]+(?:line[\s-]+)?spac(?:ed|ing)|(?:line\s+spacing\s+(?:of\s+)?)(\d+(?:\.\d+)?))\b",
    re.I,
)
_MARGIN_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*[-–\s]*(inch(?:es)?|in|cm|mm)\s+(?:all[\s-]+around\s+)?margins?\b|\bmargins?\s+(?:of\s+)?(\d+(?:\.\d+)?)\s*(inch(?:es)?|in|cm|mm)\b",
    re.I,
)
_CITATION_STYLE_RE = re.compile(
    r"\b(IEEE\s+(?:citation|reference)\s+style|APA\s+(?:style|format)|numbered\s+citations?|author[\s-]+year\s+citations?|Harvard\s+style|Vancouver\s+style|Chicago\s+style)\b",
    re.I,
)
_REQUIRED_SECTIONS_LIST_RE = re.compile(
    r"\b(?:required\s+sections?|must\s+include(?:\s+the\s+following)?\s+sections?|sections?\s+required)\s*[:\-]?\s*([^.;\n]{5,240})",
    re.I,
)
_KEYWORDS_REQ_RE = re.compile(
    r"\b(?:(\d{1,2})(?:\s*[-–to]+\s*(\d{1,2}))?\s+)?(keywords?|index\s+terms)\b[^.]{0,60}\b(required|must|include|provide|maximum|minimum|at\s+least)\b",
    re.I,
)
_FILE_FORMAT_RE = re.compile(r"\b(PDF|DOCX|Microsoft\s+Word|LaTeX)\b", re.I)
_TEMPLATE_STYLE_RE = re.compile(r"\b(IEEE|ACM|Springer\s+LNCS|LNCS|NeurIPS|ICML|ACL|APA)\b", re.I)


def extract_formatting_from_page(
    page: ParsedConferencePage,
    *,
    retrieved_at: datetime,
) -> list[dict[str, Any]]:
    """Extract formatting requirements with units, conditions, and uncertainty preservation."""
    candidates: list[dict[str, Any]] = []

    for block in page.text_blocks:
        is_uncertain = bool(_UNCERTAIN_HEDGE_RE.search(block))

        def _add(
            key: str,
            norm: dict[str, Any] | None,
            unit: str | None = None,
            conditions: str | None = None,
        ) -> None:
            candidates.append(
                {
                    "category": "formatting",
                    "requirement_key": key,
                    "raw_text": block[:500],
                    "normalized_value": norm,
                    "unit": unit,
                    "conditions": conditions,
                    "verification_status": "UNCERTAIN" if (is_uncertain or norm is None) else "VERIFIED",
                    "source_url": page.url,
                    "source_page_title": page.page_title,
                    "retrieved_at": retrieved_at,
                    "supporting_excerpt": block[:500],
                    "extraction_method": "deterministic_formatting_rule",
                    "notes": "Hedged wording detected." if is_uncertain else None,
                }
            )

        max_p = _MAX_PAGES_RE.search(block)
        if max_p:
            _add("max_page_count", {"max_pages": int(max_p.group(1))}, unit="pages")
        elif "page" in block.lower():
            rng = _EXACT_OR_RANGE_PAGES_RE.search(block)
            if rng and any(k in block.lower() for k in ("limit", "length", "paper", "submission")):
                if rng.group(2):
                    _add(
                        "page_count_range",
                        {"min_pages": int(rng.group(1)), "max_pages": int(rng.group(2))},
                        unit="pages",
                    )
                else:
                    _add("page_limit", {"pages": int(rng.group(1))}, unit="pages")

        ps = _PAPER_SIZE_RE.search(block)
        if ps:
            val = "A4" if "a4" in ps.group(1).lower() else "US Letter"
            _add("paper_size", {"paper_size": val})

        ff = _FONT_FAMILY_RE.search(block)
        if ff:
            _add("font_family", {"font_family": ff.group(1)})

        fs = _FONT_SIZE_RE.search(block)
        if fs:
            _add("font_size", {"font_size": float(fs.group(1))}, unit="pt")

        col = _COLUMN_RE.search(block)
        if col:
            layout = "double-column" if any(k in col.group(1).lower() for k in ("two", "double")) else "single-column"
            _add("column_layout", {"column_layout": layout})

        aw = _ABSTRACT_WORDS_RE.search(block)
        if aw:
            _add("abstract_word_limit", {"max_words": int(aw.group(1))}, unit="words")

        pw = _PAPER_WORD_LIMIT_RE.search(block)
        if pw and "abstract" not in block[: pw.start()].lower()[-30:]:
            max_w = int(pw.group(1).replace(",", ""))
            if max_w >= 500:
                _add("paper_word_limit", {"max_words": max_w}, unit="words")

        ls = _LINE_SPACING_RE.search(block)
        if ls:
            raw_ls = ls.group(1).lower()
            if "single" in raw_ls:
                spacing_val: float | str = 1.0
            elif "double" in raw_ls:
                spacing_val = 2.0
            elif "1.5" in raw_ls:
                spacing_val = 1.5
            elif ls.group(2):
                spacing_val = float(ls.group(2))
            else:
                spacing_val = raw_ls
            _add("line_spacing", {"line_spacing": spacing_val})

        mg = _MARGIN_RE.search(block)
        if mg:
            val_str = mg.group(1) or mg.group(3)
            unit_str = (mg.group(2) or mg.group(4) or "in").lower()
            unit_norm = "in" if unit_str.startswith("in") else unit_str
            _add("page_margins", {"margin": float(val_str), "unit": unit_norm}, unit=unit_norm)

        cs = _CITATION_STYLE_RE.search(block)
        if cs:
            _add("citation_style", {"citation_style": cs.group(1).strip()})

        rs = _REQUIRED_SECTIONS_LIST_RE.search(block)
        if rs:
            raw_sec_list = rs.group(1)
            known_sections = [
                sec
                for sec in ("abstract", "introduction", "related work", "methodology", "methods", "results", "discussion", "conclusion", "references")
                if sec in raw_sec_list.lower()
            ]
            if known_sections:
                _add("required_sections", {"sections": known_sections})

        if any(k in block.lower() for k in ("figure", "table")) and any(
            k in block.lower() for k in ("caption", "dpi", "resolution", "centered", "above", "below", "numbered")
        ):
            _add("figure_table_requirements", {"instruction": block[:300]})

        if any(k in block.lower() for k in ("author", "affiliation", "orcid")) and any(
            k in block.lower() for k in ("format", "center", "below title", "include", "omit", "must")
        ):
            _add("author_affiliation_formatting", {"instruction": block[:300]})

        kw = _KEYWORDS_REQ_RE.search(block)
        if kw:
            kw_norm: dict[str, Any] = {"required": True}
            if kw.group(1):
                kw_norm["min_keywords"] = int(kw.group(1))
            if kw.group(2):
                kw_norm["max_keywords"] = int(kw.group(2))
            _add("keywords_requirements", kw_norm)

        if any(k in block.lower() for k in ("submit", "upload", "format", "manuscript")):
            fmts = sorted({m.group(1) for m in _FILE_FORMAT_RE.finditer(block)})
            if fmts:
                _add("accepted_file_formats", {"formats": fmts})

        if any(k in block.lower() for k in ("template", "style", "formatting", "reference", "citation")) and not any(
            sk in block.lower() for sk in ("slide template", "powerpoint", "16:9", "pptx", "keynote")
        ):
            tmpl = sorted({m.group(1) for m in _TEMPLATE_STYLE_RE.finditer(block)})
            if tmpl:
                _add("template_or_style", {"templates": tmpl})

    for tmpl_url, tmpl_label in getattr(page, "template_links", ()) or ():
        candidates.append(
            {
                "category": "formatting",
                "requirement_key": "official_template_url",
                "raw_text": f"Official template link ({tmpl_label}): {tmpl_url}",
                "normalized_value": {"url": tmpl_url, "label": tmpl_label},
                "unit": None,
                "conditions": None,
                "verification_status": "VERIFIED",
                "source_url": page.url,
                "source_page_title": page.page_title,
                "retrieved_at": retrieved_at,
                "supporting_excerpt": f"{tmpl_label} -> {tmpl_url}"[:500],
                "extraction_method": "html_template_link_discovery",
                "notes": "Discovered downloadable template/style link on conference page.",
            }
        )

    return candidates
