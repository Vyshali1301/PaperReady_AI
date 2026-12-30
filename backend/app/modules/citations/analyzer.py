import re
from typing import Any

import httpx

from app.modules.citations.crossref_client import verify_doi_with_crossref
from app.modules.citations.reference_verifier import verify_all_references
from app.modules.nlp.text_utils import normalize_whitespace

_NUMERIC_CITE_RE = re.compile(r"\[(\d+(?:\s*[-–—,]\s*\d+)*)\]")
_PAREN_CITE_RE = re.compile(r"\(([^()]*?\b(?:19|20)\d{2}[a-z]?\b[^()]*?)\)")
_NARRATIVE_CITE_RE = re.compile(
    r"\b([A-Z][A-Za-z'-]+(?:\s+(?:et\s+al\.|and\s+[A-Z][A-Za-z'-]+|&\s+[A-Z][A-Za-z'-]+))?)\s*\(((?:19|20)\d{2}[a-z]?)\)"
)
_AUTHOR_YEAR_PART_RE = re.compile(
    r"([A-Z][A-Za-z'-]+)(?:\s+(?:et\s+al\.|and\s+[A-Z][A-Za-z'-]+|&\s+[A-Z][A-Za-z'-]+))?[,\s]+((?:19|20)\d{2}[a-z]?)"
)

_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
_URL_RE = re.compile(r"\bhttps?://[^\s<>\]\)]+", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b((?:19|20)\d{2}[a-z]?)\b")
_LEADING_REF_NUM_RE = re.compile(r"^\s*(?:\[(\d+)\]|(\d+)\.)\s+(.*)$")
_QUOTED_TITLE_RE = re.compile(r'[“"]([^"”]{4,})["”]')

_NON_CITATION_PREFIXES = ("fig", "figure", "tab", "table", "eq", "equation", "sec", "section")


def _expand_numeric_group(expr: str) -> list[int]:
    nums: list[int] = []
    for part in re.split(r"\s*,\s*", expr.strip()):
        range_m = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", part.strip())
        if range_m:
            start, end = int(range_m.group(1)), int(range_m.group(2))
            if start <= end and (end - start) <= 50:
                nums.extend(range(start, end + 1))
        elif part.strip().isdigit():
            nums.append(int(part.strip()))
    return nums


def _detect_citation_style(numeric_count: int, author_year_count: int) -> tuple[str, str]:
    total = numeric_count + author_year_count
    if total == 0:
        return "unknown", "low"
    if numeric_count > 0 and author_year_count == 0:
        return "numeric", "high" if numeric_count >= 2 else "medium"
    if author_year_count > 0 and numeric_count == 0:
        return "author_year", "high" if author_year_count >= 2 else "medium"
    return "mixed", "medium"


def _locate_references_paragraphs(
    paragraphs: list[dict[str, Any]],
    structure_result: dict[str, Any] | None,
) -> tuple[bool, list[dict[str, Any]]]:
    """Return (found_section, reference_paragraphs) using structure_result or heading scan."""
    if structure_result:
        sections = structure_result.get("sections", [])
        for idx, sec in enumerate(sections):
            if sec.get("canonical_type") == "references":
                start_idx = sec.get("start_paragraph_index", 0) + 1
                end_idx = (
                    sections[idx + 1]["start_paragraph_index"] - 1
                    if idx + 1 < len(sections)
                    else paragraphs[-1]["index"] if paragraphs else start_idx
                )
                ref_paras = [
                    p
                    for p in paragraphs
                    if start_idx <= p.get("index", -1) <= end_idx and (p.get("text") or "").strip()
                ]
                return True, ref_paras

    # Fallback scan
    in_refs = False
    ref_paras = []
    for p in paragraphs:
        text = (p.get("text") or "").strip()
        if not text:
            continue
        if p.get("is_heading") and text.lower().strip(":") in ("references", "bibliography", "works cited"):
            in_refs = True
            continue
        if in_refs:
            if p.get("is_heading"):
                break
            ref_paras.append(p)
    return in_refs, ref_paras


def _parse_reference_entry(raw_text: str, idx: int) -> dict[str, Any]:
    """Parse a single bibliography entry into structured fields."""
    cleaned = normalize_whitespace(raw_text)
    num_m = _LEADING_REF_NUM_RE.match(cleaned)
    ref_number: int | None = None
    body_text = cleaned
    if num_m:
        num_str = num_m.group(1) or num_m.group(2)
        ref_number = int(num_str)
        body_text = num_m.group(3).strip()

    doi_m = _DOI_RE.search(body_text)
    doi = doi_m.group(1).rstrip(".,;") if doi_m else None

    url_m = _URL_RE.search(body_text)
    url = url_m.group(0).rstrip(".,;") if url_m else None

    year_m = _YEAR_RE.search(body_text)
    year = year_m.group(1) if year_m else None

    # Heuristic extraction of authors, title, and venue (IEEE quoted-title, Author-Year, or sentence-split)
    authors: str | None = None
    title: str | None = None
    venue: str | None = None

    quoted_m = _QUOTED_TITLE_RE.search(body_text)
    if quoted_m:
        title = quoted_m.group(1).strip(" ,.")
        before_q = body_text[: quoted_m.start()].strip(" ,.")
        if before_q:
            authors = before_q
        after_q = body_text[quoted_m.end() :].strip(" ,.")
        if after_q:
            venue = after_q
    elif year_m:
        before_year = body_text[: year_m.start()].strip(" (,.")
        after_year = body_text[year_m.end() :].strip(" ).,:")
        if after_year and len(after_year.split()) >= 2:
            if before_year:
                authors = before_year
            parts = [p.strip() for p in re.split(r"\.\s+", after_year, maxsplit=2) if p.strip()]
            if parts:
                title = parts[0]
            if len(parts) > 1:
                venue = parts[1]
        else:
            # Year appears at the end (e.g. IEEE/numbered without quotes)
            parts = [p.strip() for p in re.split(r"\.\s+|,\s+", before_year, maxsplit=2) if p.strip()]
            if parts:
                authors = parts[0]
            if len(parts) > 1:
                title = parts[1]
            if len(parts) > 2:
                venue = parts[2]
    else:
        parts = [p.strip() for p in re.split(r"\.\s+", body_text, maxsplit=2) if p.strip()]
        if parts:
            authors = parts[0]
        if len(parts) > 1:
            title = parts[1]
        if len(parts) > 2:
            venue = parts[2]

    incomplete_reasons: list[str] = []
    if not authors:
        incomplete_reasons.append("Missing author(s).")
    if not year:
        incomplete_reasons.append("Missing publication year.")
    if not title or len(title.split()) < 2:
        incomplete_reasons.append("Missing or unusually short title.")
    if not venue and not doi and not url:
        incomplete_reasons.append("Missing venue, publisher, or DOI/URL.")
    if len(body_text.split()) < 5:
        incomplete_reasons.append("Reference entry is too short to be complete.")

    return {
        "ref_id": f"ref-{idx + 1}",
        "number": ref_number,
        "raw_text": cleaned,
        "authors": authors,
        "year": year,
        "title": title,
        "venue": venue,
        "doi": doi,
        "url": url,
        "is_incomplete": len(incomplete_reasons) > 0,
        "incomplete_reasons": incomplete_reasons,
        "source_status": "extracted_from_document",
        "internal_match_status": "unmatched",
        "external_verification_status": "not_externally_verified",
        "external_verification_reason": None,
        "external_title": None,
    }


def analyze_citations_and_references(
    extracted_content: dict[str, Any],
    *,
    structure_result: dict[str, Any] | None = None,
    verify_external: bool = False,
    http_client: httpx.Client | None = None,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """
    Run Module E (In-Text Citation Extraction) and Module F (Reference-List Analysis).

    Returns (citations_result, references_result, findings).
    """
    paragraphs: list[dict[str, Any]] = extracted_content.get("paragraphs", [])
    findings: list[dict[str, Any]] = []

    found_ref_section, ref_paragraphs = _locate_references_paragraphs(paragraphs, structure_result)
    ref_para_indices = {p.get("index") for p in ref_paragraphs}

    # Map paragraph index -> section heading text
    para_to_section: dict[int, str] = {}
    if structure_result:
        for sec in structure_result.get("sections", []):
            start = sec.get("start_paragraph_index", 0)
            end = sec.get("end_paragraph_index", start)
            for idx in range(start, end + 1):
                para_to_section[idx] = sec.get("heading_text", "Unknown")

    # Module E: Extract in-text citations (excluding references section)
    in_text_citations: list[dict[str, Any]] = []
    numeric_cite_count = 0
    author_year_cite_count = 0

    for para in paragraphs:
        p_idx = para.get("index", 0)
        if p_idx in ref_para_indices or para.get("is_heading"):
            continue
        text = (para.get("text") or "").strip()
        if not text:
            continue

        section_name = para_to_section.get(p_idx, "Document Body")

        # 1. Numeric citations: [1], [2, 3], [4-6]
        for match in _NUMERIC_CITE_RE.finditer(text):
            nums = _expand_numeric_group(match.group(1))
            if not nums:
                continue
            numeric_cite_count += 1
            in_text_citations.append(
                {
                    "citation_id": f"cite-{len(in_text_citations) + 1}",
                    "style": "numeric",
                    "raw_text": match.group(0),
                    "numeric_ids": nums,
                    "author_surname": None,
                    "year": None,
                    "paragraph_index": p_idx,
                    "section": section_name,
                    "matched_ref_ids": [],
                }
            )

        # 2. Parenthetical author-year citations: (Smith, 2020; Lee et al., 2021)
        for match in _PAREN_CITE_RE.finditer(text):
            inner = match.group(1).strip()
            lowered_inner = inner.lower()
            if any(lowered_inner.startswith(pref) for pref in _NON_CITATION_PREFIXES):
                continue

            sub_matches = list(_AUTHOR_YEAR_PART_RE.finditer(inner))
            if not sub_matches:
                continue
            for sub in sub_matches:
                author_year_cite_count += 1
                in_text_citations.append(
                    {
                        "citation_id": f"cite-{len(in_text_citations) + 1}",
                        "style": "author_year_parenthetical",
                        "raw_text": match.group(0),
                        "numeric_ids": [],
                        "author_surname": sub.group(1),
                        "year": sub.group(2),
                        "paragraph_index": p_idx,
                        "section": section_name,
                        "matched_ref_ids": [],
                    }
                )

        # 3. Narrative author-year citations: Smith (2020)
        for match in _NARRATIVE_CITE_RE.finditer(text):
            surname = match.group(1).split()[0]
            if surname.lower() in _NON_CITATION_PREFIXES:
                continue
            author_year_cite_count += 1
            in_text_citations.append(
                {
                    "citation_id": f"cite-{len(in_text_citations) + 1}",
                    "style": "author_year_narrative",
                    "raw_text": match.group(0),
                    "numeric_ids": [],
                    "author_surname": surname,
                    "year": match.group(2),
                    "paragraph_index": p_idx,
                    "section": section_name,
                    "matched_ref_ids": [],
                }
            )

    detected_style, style_confidence = _detect_citation_style(
        numeric_cite_count, author_year_cite_count
    )

    # Module F: Parse reference entries
    parsed_refs = [
        _parse_reference_entry(p.get("text", ""), idx)
        for idx, p in enumerate(ref_paragraphs)
    ]

    # Detect duplicate references (by DOI or normalized raw_text without leading number)
    seen_dois: dict[str, str] = {}
    seen_texts: dict[str, str] = {}
    duplicate_refs: list[dict[str, str]] = []
    for ref in parsed_refs:
        if ref["doi"]:
            doi_key = ref["doi"].lower()
            if doi_key in seen_dois:
                duplicate_refs.append({"ref_id": ref["ref_id"], "duplicate_of": seen_dois[doi_key], "reason": "Matching DOI"})
            else:
                seen_dois[doi_key] = ref["ref_id"]

        norm_body = _LEADING_REF_NUM_RE.sub(r"\3", ref["raw_text"]).lower()
        if norm_body in seen_texts:
            duplicate_refs.append({"ref_id": ref["ref_id"], "duplicate_of": seen_texts[norm_body], "reason": "Identical reference text"})
        else:
            seen_texts[norm_body] = ref["ref_id"]

    # Match in-text citations to reference entries
    ref_by_number: dict[int, dict[str, Any]] = {}
    for idx, ref in enumerate(parsed_refs):
        num_key = ref["number"] if ref["number"] is not None else (idx + 1)
        ref_by_number.setdefault(num_key, ref)

    unmatched_citations: list[dict[str, Any]] = []
    for cite in in_text_citations:
        matched_ids: list[str] = []
        if cite["style"] == "numeric":
            for num in cite["numeric_ids"]:
                target_ref = ref_by_number.get(num)
                if target_ref is not None:
                    matched_ids.append(target_ref["ref_id"])
                    target_ref["internal_match_status"] = "matched_internally"
        else:
            surname = (cite["author_surname"] or "").lower()
            year = (cite["year"] or "").lower()
            for ref in parsed_refs:
                ref_raw_lower = ref["raw_text"].lower()
                if surname and year and surname in ref_raw_lower and year in ref_raw_lower:
                    matched_ids.append(ref["ref_id"])
                    ref["internal_match_status"] = "matched_internally"

        cite["matched_ref_ids"] = matched_ids
        if not matched_ids:
            unmatched_citations.append(cite)

    unused_references = [
        ref for ref in parsed_refs if ref["internal_match_status"] != "matched_internally"
    ]
    incomplete_references = [ref for ref in parsed_refs if ref["is_incomplete"]]

    # Multi-source scholarly reference verification (every reference attempted)
    verification_summary: dict[str, int] | None = None
    if verify_external and parsed_refs:
        ver_results, verification_summary = verify_all_references(parsed_refs, client=http_client)
        for ref, vres in zip(parsed_refs, ver_results):
            v_status = vres["verification_status"]
            ref["external_verification_status"] = v_status
            ref["external_verification_reason"] = vres["explanation"]
            ref["external_title"] = (vres.get("matched_record") or {}).get("title")
            ref["matched_record"] = vres.get("matched_record")
            ref["mismatched_fields"] = vres.get("mismatched_fields") or []
            ref["source_provider"] = vres.get("source_provider")
            ref["source_url"] = vres.get("source_url")
            ref["doi_resolves"] = vres.get("doi_resolves")
            ref["is_cached"] = vres.get("is_cached", False)
            ref["verified_at"] = vres.get("verified_at")
            ref["providers_checked"] = vres.get("providers_checked") or []

            if v_status == "METADATA_MISMATCH":
                mismatched_str = "; ".join(
                    f"{m['field']}: cited '{m.get('cited')}' vs published '{m.get('published')}'"
                    for m in (vres.get("mismatched_fields") or [])
                )
                findings.append(
                    {
                        "module_name": "citations",
                        "finding_id": f"ref-metadata-mismatch-{ref['ref_id']}",
                        "status": "ISSUE",
                        "severity": "high",
                        "short_description": f"Reference {ref['ref_id']} has bibliographic metadata mismatch ({vres.get('source_provider') or 'Scholarly API'}).",
                        "detailed_explanation": f"{vres['explanation']} ({mismatched_str})",
                        "evidence": [ref["raw_text"]],
                        "location": "References",
                        "confidence": "high",
                        "limitations": "Metadata comparison is based on automated scholarly API records.",
                        "suggested_action": f"Update {ref['ref_id']} to match the published record ({mismatched_str}).",
                    }
                )
            elif v_status == "CONFLICTING_RECORDS":
                findings.append(
                    {
                        "module_name": "citations",
                        "finding_id": f"ref-conflicting-{ref['ref_id']}",
                        "status": "WARNING",
                        "severity": "medium",
                        "short_description": f"Conflicting scholarly records found for {ref['ref_id']}.",
                        "detailed_explanation": vres["explanation"],
                        "evidence": [ref["raw_text"]],
                        "location": "References",
                        "confidence": "medium",
                        "limitations": "External databases returned disagreeing metadata.",
                        "suggested_action": f"Verify the publisher's official record for {ref['ref_id']}.",
                    }
                )
            elif v_status == "NOT_FOUND":
                findings.append(
                    {
                        "module_name": "citations",
                        "finding_id": f"ref-not-found-{ref['ref_id']}",
                        "status": "WARNING",
                        "severity": "medium",
                        "short_description": f"Reference {ref['ref_id']} could not be matched in Crossref, OpenAlex, or Semantic Scholar.",
                        "detailed_explanation": vres["explanation"],
                        "evidence": [ref["raw_text"]],
                        "location": "References",
                        "confidence": "medium",
                        "limitations": "An unindexed, recent, or regional publication may still be genuine.",
                        "suggested_action": f"Double-check the title, authors, year, and DOI of {ref['ref_id']}.",
                    }
                )

    # Findings for Citations & References
    if not found_ref_section:
        findings.append(
            {
                "module_name": "citations",
                "finding_id": "ref-section-missing",
                "status": "ISSUE",
                "severity": "high",
                "short_description": "No References / Bibliography section was detected.",
                "detailed_explanation": "Cannot verify in-text citations against a reference list because no References heading was found.",
                "evidence": [],
                "location": "Document",
                "confidence": "high",
                "limitations": "Non-standard bibliography headings may not be detected.",
                "suggested_action": "Add a clearly titled 'References' section at the end of the paper.",
            }
        )
    elif not parsed_refs:
        findings.append(
            {
                "module_name": "citations",
                "finding_id": "ref-section-empty",
                "status": "ISSUE",
                "severity": "high",
                "short_description": "References section was detected but contains no reference entries.",
                "detailed_explanation": "Zero bibliography paragraphs were found under the References heading.",
                "evidence": [],
                "location": "References",
                "confidence": "high",
                "limitations": "References placed inside a table or embedded object are not parsed as paragraphs.",
                "suggested_action": "Populate the References section with properly formatted entries.",
            }
        )

    if unmatched_citations:
        findings.append(
            {
                "module_name": "citations",
                "finding_id": "cite-unmatched-in-text",
                "status": "ISSUE",
                "severity": "high",
                "short_description": f"Detected {len(unmatched_citations)} in-text citation(s) without a matching reference entry.",
                "detailed_explanation": "These citations could not be matched to any extracted entry in the References section.",
                "evidence": [f"{c['raw_text']} (para {c['paragraph_index']})" for c in unmatched_citations[:8]],
                "location": ", ".join(sorted({c["section"] for c in unmatched_citations})[:5]),
                "confidence": "medium",
                "limitations": "Author-year matching checks surname and year presence in the reference entry.",
                "suggested_action": "Add missing entries to the References list or correct citation keys.",
            }
        )
    elif in_text_citations and parsed_refs:
        findings.append(
            {
                "module_name": "citations",
                "finding_id": "cite-all-matched",
                "status": "PASS",
                "severity": "info",
                "short_description": f"All {len(in_text_citations)} extracted in-text citation(s) matched reference entries.",
                "detailed_explanation": "Every detected numeric or author-year citation mapped to an entry in the References section.",
                "evidence": [c["raw_text"] for c in in_text_citations[:8]],
                "location": "Body text",
                "confidence": style_confidence,
                "limitations": "Internal matching verifies presence in the reference list, not bibliographic accuracy.",
                "suggested_action": None,
            }
        )

    if unused_references:
        findings.append(
            {
                "module_name": "citations",
                "finding_id": "ref-unused-entries",
                "status": "WARNING",
                "severity": "medium",
                "short_description": f"{len(unused_references)} reference entry/entries appear uncited in the body text.",
                "detailed_explanation": "These bibliography entries were not matched to any extracted in-text citation.",
                "evidence": [r["raw_text"][:120] for r in unused_references[:5]],
                "location": "References",
                "confidence": "medium",
                "limitations": "Unrecognized citation formats in body text may cause false uncited warnings.",
                "suggested_action": "Cite all listed references in the text or remove unused entries.",
            }
        )

    if duplicate_refs:
        findings.append(
            {
                "module_name": "citations",
                "finding_id": "ref-duplicate-entries",
                "status": "ISSUE",
                "severity": "medium",
                "short_description": f"Detected {len(duplicate_refs)} possible duplicate reference entry/entries.",
                "detailed_explanation": "Multiple reference entries share the same DOI or identical normalized text.",
                "evidence": [f"{d['ref_id']} duplicates {d['duplicate_of']} ({d['reason']})" for d in duplicate_refs],
                "location": "References",
                "confidence": "high",
                "limitations": None,
                "suggested_action": "Remove duplicate bibliography entries.",
            }
        )

    if incomplete_references:
        findings.append(
            {
                "module_name": "citations",
                "finding_id": "ref-incomplete-entries",
                "status": "WARNING",
                "severity": "medium",
                "short_description": f"Detected {len(incomplete_references)} potentially incomplete reference entry/entries.",
                "detailed_explanation": "One or more references appear to be missing a publication year or title.",
                "evidence": [f"{r['ref_id']}: {', '.join(r['incomplete_reasons'])}" for r in incomplete_references[:5]],
                "location": "References",
                "confidence": "medium",
                "limitations": "Non-standard citation styles may trigger heuristic field warnings.",
                "suggested_action": "Verify completeness (authors, year, title, venue/DOI) of flagged references.",
            }
        )

    citations_result = {
        "detected_style": detected_style,
        "style_confidence": style_confidence,
        "total_in_text_citations": len(in_text_citations),
        "numeric_citation_count": numeric_cite_count,
        "author_year_citation_count": author_year_cite_count,
        "citations": in_text_citations,
        "unmatched_citations_count": len(unmatched_citations),
    }

    references_result = {
        "references_section_found": found_ref_section,
        "total_references": len(parsed_refs),
        "external_verification_attempted": verify_external,
        "verification_summary": verification_summary,
        "references": parsed_refs,
        "unused_references_count": len(unused_references),
        "incomplete_references_count": len(incomplete_references),
        "duplicate_references": duplicate_refs,
    }

    return citations_result, references_result, findings
