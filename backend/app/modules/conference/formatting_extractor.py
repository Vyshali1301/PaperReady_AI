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

        if any(k in block.lower() for k in ("submit", "upload", "format", "manuscript")):
            fmts = sorted({m.group(1) for m in _FILE_FORMAT_RE.finditer(block)})
            if fmts:
                _add("accepted_file_formats", {"formats": fmts})

        if any(k in block.lower() for k in ("template", "style", "formatting", "reference", "citation")):
            tmpl = sorted({m.group(1) for m in _TEMPLATE_STYLE_RE.finditer(block)})
            if tmpl:
                _add("template_or_style", {"templates": tmpl})

    return candidates
