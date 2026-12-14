from dataclasses import dataclass
from difflib import SequenceMatcher
import re
from typing import Any


@dataclass(frozen=True)
class AnchorCandidate:
    """Deterministic document location anchor resolved from extracted DOCX content."""

    finding_id: str
    analysis_module: str
    issue_category: str
    severity: str
    source_format: str
    section_name: str | None
    heading_text: str | None
    paragraph_index: int | None
    page_number: int | None
    block_index: int | None
    bbox: list[float] | None
    table_index: int | None
    table_row_index: int | None
    table_col_index: int | None
    char_start: int | None
    char_end: int | None
    exact_excerpt: str | None
    context_before: str | None
    context_after: str | None
    matching_method: str
    matching_confidence: float
    explanation: str


def _normalize_with_map(text: str) -> tuple[str, list[int]]:
    """
    Normalize whitespace and typographic punctuation while preserving a map
    from each normalized character index back to its original raw_text index.
    """
    norm_chars: list[str] = []
    idx_map: list[int] = []
    replacements = {
        "\u201c": '"',
        "\u201d": '"',
        "\u2018": "'",
        "\u2019": "'",
        "\u2013": "-",
        "\u2014": "-",
    }
    in_space = False
    for raw_i, ch in enumerate(text):
        mapped = replacements.get(ch, ch)
        if mapped.isspace():
            if not in_space and norm_chars:
                norm_chars.append(" ")
                idx_map.append(raw_i)
            in_space = True
        else:
            in_space = False
            norm_chars.append(mapped)
            idx_map.append(raw_i)
    if norm_chars and norm_chars[-1] == " ":
        norm_chars.pop()
        idx_map.pop()
    return "".join(norm_chars), idx_map


def _collect_blocks(extracted_content: dict[str, Any]) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for p in extracted_content.get("paragraphs", []):
        raw_text = p.get("raw_text")
        if raw_text is None:
            raw_text = p.get("text", "")
        if not raw_text.strip():
            continue
        blocks.append(
            {
                "kind": "paragraph",
                "paragraph_index": p.get("index"),
                "page_number": p.get("page_number"),
                "block_index": p.get("block_index"),
                "bbox": p.get("bbox"),
                "table_index": None,
                "table_row_index": None,
                "table_col_index": None,
                "section": p.get("section"),
                "heading_text": p.get("text") if p.get("is_heading") else p.get("section"),
                "raw_text": raw_text,
            }
        )

    for t in extracted_content.get("tables", []):
        t_idx = t.get("index")
        t_sec = t.get("section")
        cells = t.get("cells")
        if cells:
            for c in cells:
                raw_text = c.get("raw_text")
                if raw_text is None:
                    raw_text = c.get("text", "")
                if not raw_text.strip():
                    continue
                blocks.append(
                    {
                        "kind": "table_cell",
                        "paragraph_index": None,
                        "table_index": t_idx,
                        "table_row_index": c.get("row_index"),
                        "table_col_index": c.get("col_index"),
                        "section": t_sec,
                        "heading_text": t_sec,
                        "raw_text": raw_text,
                    }
                )
        else:
            for r_i, row in enumerate(t.get("rows", [])):
                for c_i, cell_text in enumerate(row):
                    if not (cell_text or "").strip():
                        continue
                    blocks.append(
                        {
                            "kind": "table_cell",
                            "paragraph_index": None,
                            "table_index": t_idx,
                            "table_row_index": r_i,
                            "table_col_index": c_i,
                            "section": t_sec,
                            "heading_text": t_sec,
                            "raw_text": cell_text,
                        }
                    )
    return blocks


def _section_matches(block_section: str | None, hint: str | None) -> bool:
    if not block_section or not hint:
        return False
    b = block_section.strip().lower()
    h = hint.strip().lower()
    return h in b or b in h


def _resolve_section_only(
    extracted_content: dict[str, Any],
    *,
    finding_id: str,
    analysis_module: str,
    issue_category: str,
    severity: str,
    source_format: str,
    section_hint: str | None,
    reason: str,
) -> AnchorCandidate:
    if section_hint:
        for h in extracted_content.get("headings", []):
            if _section_matches(h.get("text"), section_hint):
                return AnchorCandidate(
                    finding_id=finding_id,
                    analysis_module=analysis_module,
                    issue_category=issue_category,
                    severity=severity,
                    source_format=source_format,
                    section_name=h.get("text"),
                    heading_text=h.get("text"),
                    paragraph_index=h.get("index"),
                    table_index=None,
                    table_row_index=None,
                    table_col_index=None,
                    page_number=h.get("page_number"),
                    block_index=None,
                    bbox=None,
                    char_start=None,
                    char_end=None,
                    exact_excerpt=None,
                    context_before=None,
                    context_after=None,
                    matching_method="SECTION_ONLY",
                    matching_confidence=0.35,
                    explanation=f"{reason} Anchored to matching section heading '{h.get('text')}'.",
                )

    return AnchorCandidate(
        finding_id=finding_id,
        analysis_module=analysis_module,
        issue_category=issue_category,
        severity=severity,
        source_format=source_format,
        section_name=section_hint,
        heading_text=None,
        paragraph_index=None,
        table_index=None,
        table_row_index=None,
        table_col_index=None,
        page_number=None,
        block_index=None,
        bbox=None,
        char_start=None,
        char_end=None,
        exact_excerpt=None,
        context_before=None,
        context_after=None,
        matching_method="UNANCHORED",
        matching_confidence=0.0,
        explanation=reason,
    )


def match_finding_to_document(
    extracted_content: dict[str, Any] | None,
    *,
    finding_id: str,
    analysis_module: str,
    issue_category: str,
    severity: str,
    excerpt: str | None,
    source_format: str = "docx",
    section_hint: str | None = None,
    paragraph_index_hint: int | None = None,
    page_number_hint: int | None = None,
    table_index_hint: int | None = None,
    context_before: str | None = None,
    context_after: str | None = None,
) -> AnchorCandidate:
    """
    Deterministically anchor a finding to its exact DOCX paragraph/table-cell span.

    Strategy:
    1. Exact matching (narrowed by paragraph/table/section hints and context).
    2. Ambiguous repeated matches are never arbitrarily picked.
    3. Conservative fuzzy matching (never mislabeled as EXACT).
    4. SECTION_ONLY fallback if section heading matches.
    5. UNANCHORED fallback otherwise.
    """
    if not extracted_content:
        return AnchorCandidate(
            finding_id=finding_id,
            analysis_module=analysis_module,
            issue_category=issue_category,
            severity=severity,
            source_format=source_format,
            section_name=section_hint,
            heading_text=None,
            paragraph_index=None,
            table_index=None,
            table_row_index=None,
            table_col_index=None,
            page_number=None,
            block_index=None,
            bbox=None,
            char_start=None,
            char_end=None,
            exact_excerpt=None,
            context_before=None,
            context_after=None,
            matching_method="UNANCHORED",
            matching_confidence=0.0,
            explanation="No extracted document content available for anchoring.",
        )

    clean_excerpt = (excerpt or "").strip()
    if not clean_excerpt:
        return _resolve_section_only(
            extracted_content,
            finding_id=finding_id,
            analysis_module=analysis_module,
            issue_category=issue_category,
            severity=severity,
            source_format=source_format,
            section_hint=section_hint,
            reason="Finding has no text excerpt for span anchoring.",
        )

    blocks = _collect_blocks(extracted_content)
    exact_hits: list[tuple[dict[str, Any], int, int]] = []
    for blk in blocks:
        raw_text = blk["raw_text"]
        pos = 0
        while True:
            idx = raw_text.find(clean_excerpt, pos)
            if idx == -1:
                break
            exact_hits.append((blk, idx, idx + len(clean_excerpt)))
            pos = idx + 1

    if exact_hits:
        candidates = exact_hits
        disambiguation_note = "Unique exact match found in extracted content."

        if len(candidates) > 1 and page_number_hint is not None:
            narrowed = [c for c in candidates if c[0].get("page_number") == page_number_hint]
            if narrowed:
                candidates = narrowed
                disambiguation_note = f"Exact match narrowed by page_number={page_number_hint}."

        if len(candidates) > 1 and paragraph_index_hint is not None:
            narrowed = [c for c in candidates if c[0]["paragraph_index"] == paragraph_index_hint]
            if narrowed:
                candidates = narrowed
                disambiguation_note = f"Exact match narrowed by paragraph_index={paragraph_index_hint}."

        if len(candidates) > 1 and table_index_hint is not None:
            narrowed = [c for c in candidates if c[0]["table_index"] == table_index_hint]
            if narrowed:
                candidates = narrowed
                disambiguation_note = f"Exact match narrowed by table_index={table_index_hint}."

        if len(candidates) > 1 and (context_before or context_after):
            ctx_narrowed = []
            for blk, start, end in candidates:
                raw_text = blk["raw_text"]
                before_ok = True
                after_ok = True
                if context_before:
                    before_ok = context_before.strip() in raw_text[max(0, start - 120) : start]
                if context_after:
                    after_ok = context_after.strip() in raw_text[end : min(len(raw_text), end + 120)]
                if before_ok and after_ok:
                    ctx_narrowed.append((blk, start, end))
            if ctx_narrowed:
                candidates = ctx_narrowed
                disambiguation_note = "Exact match disambiguated using surrounding context."

        if len(candidates) > 1 and section_hint:
            sec_narrowed = [c for c in candidates if _section_matches(c[0]["section"], section_hint)]
            if sec_narrowed:
                candidates = sec_narrowed
                disambiguation_note = f"Exact match narrowed by section '{section_hint}'."

        if len(candidates) == 1:
            blk, start, end = candidates[0]
            raw_text = blk["raw_text"]
            return AnchorCandidate(
                finding_id=finding_id,
                analysis_module=analysis_module,
                issue_category=issue_category,
                severity=severity,
                source_format=source_format,
                section_name=blk["section"],
                heading_text=blk["heading_text"],
                paragraph_index=blk["paragraph_index"],
                page_number=blk.get("page_number"),
                block_index=blk.get("block_index"),
                bbox=blk.get("bbox"),
                table_index=blk["table_index"],
                table_row_index=blk["table_row_index"],
                table_col_index=blk["table_col_index"],
                char_start=start,
                char_end=end,
                exact_excerpt=raw_text[start:end],
                context_before=raw_text[max(0, start - 60) : start] or None,
                context_after=raw_text[end : min(len(raw_text), end + 60)] or None,
                matching_method="EXACT",
                matching_confidence=1.0 if len(exact_hits) == 1 else 0.98,
                explanation=disambiguation_note,
            )

        return _resolve_section_only(
            extracted_content,
            finding_id=finding_id,
            analysis_module=analysis_module,
            issue_category=issue_category,
            severity=severity,
            source_format=source_format,
            section_hint=section_hint,
            reason=f"Ambiguous exact match: {len(candidates)} identical occurrences found without disambiguating context.",
        )

    # Conservative fuzzy matching (only when exact match failed and excerpt has >= 8 chars)
    norm_excerpt, _ = _normalize_with_map(clean_excerpt)
    if len(norm_excerpt) >= 8:
        fuzzy_hits: list[tuple[float, dict[str, Any], int, int]] = []
        for blk in blocks:
            raw_text = blk["raw_text"]
            norm_raw, idx_map = _normalize_with_map(raw_text)
            if not norm_raw:
                continue

            # Check normalized substring first (whitespace / smart-quote differences)
            n_idx = norm_raw.find(norm_excerpt)
            if n_idx != -1:
                raw_start = idx_map[n_idx]
                raw_end = idx_map[n_idx + len(norm_excerpt) - 1] + 1
                fuzzy_hits.append((0.95, blk, raw_start, raw_end))
                continue

            if len(norm_raw) < len(norm_excerpt) * 0.7:
                continue

            win_len = len(norm_excerpt)
            best_ratio = 0.0
            best_span: tuple[int, int] | None = None
            step = max(1, min(4, win_len // 10))
            for i in range(0, max(1, len(norm_raw) - win_len + 1), step):
                window = norm_raw[i : i + win_len]
                ratio = SequenceMatcher(None, norm_excerpt.lower(), window.lower()).ratio()
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_span = (i, min(len(norm_raw) - 1, i + win_len - 1))

            if best_ratio >= 0.84 and best_span is not None:
                raw_start = idx_map[best_span[0]]
                raw_end = idx_map[best_span[1]] + 1
                fuzzy_hits.append((best_ratio, blk, raw_start, raw_end))

        if fuzzy_hits:
            fuzzy_hits.sort(key=lambda x: x[0], reverse=True)
            top_ratio, top_blk, top_start, top_end = fuzzy_hits[0]
            tied = [h for h in fuzzy_hits if abs(h[0] - top_ratio) <= 0.02]
            if len(tied) == 1:
                raw_text = top_blk["raw_text"]
                return AnchorCandidate(
                    finding_id=finding_id,
                    analysis_module=analysis_module,
                    issue_category=issue_category,
                    severity=severity,
                    source_format=source_format,
                    section_name=top_blk["section"],
                    heading_text=top_blk["heading_text"],
                    paragraph_index=top_blk["paragraph_index"],
                    page_number=top_blk.get("page_number"),
                    block_index=top_blk.get("block_index"),
                    bbox=top_blk.get("bbox"),
                    table_index=top_blk["table_index"],
                    table_row_index=top_blk["table_row_index"],
                    table_col_index=top_blk["table_col_index"],
                    char_start=top_start,
                    char_end=top_end,
                    exact_excerpt=raw_text[top_start:top_end],
                    context_before=raw_text[max(0, top_start - 60) : top_start] or None,
                    context_after=raw_text[top_end : min(len(raw_text), top_end + 60)] or None,
                    matching_method="FUZZY",
                    matching_confidence=round(min(0.92, top_ratio * 0.9), 3),
                    explanation=f"Conservative fuzzy match (similarity={top_ratio:.2f}) mapped to original character offsets.",
                )

            return _resolve_section_only(
                extracted_content,
                finding_id=finding_id,
                analysis_module=analysis_module,
                issue_category=issue_category,
                severity=severity,
                source_format=source_format,
                section_hint=section_hint,
                reason="Ambiguous fuzzy match: multiple blocks scored similarly.",
            )

    return _resolve_section_only(
        extracted_content,
        finding_id=finding_id,
        analysis_module=analysis_module,
        issue_category=issue_category,
        severity=severity,
        source_format=source_format,
        section_hint=section_hint,
        reason="Exact and conservative fuzzy matching found no reliable text match.",
    )
