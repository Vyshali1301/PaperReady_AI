import re
from typing import Any

from app.modules.nlp.text_utils import count_words, normalize_whitespace, split_sentences

EXPECTED_CORE_SECTIONS = (
    "abstract",
    "introduction",
    "methodology",
    "results",
    "conclusion",
    "references",
)

OPTIONAL_SECTIONS = (
    "related_work",
    "discussion",
    "acknowledgements",
)

CANONICAL_ORDER_RANKS: dict[str, int] = {
    "abstract": 0,
    "introduction": 1,
    "background": 2,
    "related_work": 2,
    "system_overview": 2,
    "methodology": 3,
    "system_design": 3,
    "experimental_setup": 3,
    "implementation": 3,
    "results": 4,
    "results_and_discussion": 4,
    "discussion": 5,
    "conclusion": 6,
    "future_work": 6,
    "acknowledgements": 7,
    "references": 8,
}

# Preserve CANONICAL_ORDER list for any external callers
CANONICAL_ORDER = [
    "abstract",
    "introduction",
    "related_work",
    "methodology",
    "results",
    "discussion",
    "conclusion",
    "acknowledgements",
    "references",
]

SECTION_ALIASES: dict[str, str] = {
    "abstract": "abstract",
    "summary": "abstract",
    "introduction": "introduction",
    "background and introduction": "introduction",
    "system overview": "system_overview",
    "overview": "system_overview",
    "related work": "related_work",
    "related works": "related_work",
    "related studies": "related_work",
    "literature review": "related_work",
    "prior work": "related_work",
    "state of the art": "related_work",
    "background": "background",
    "methodology": "methodology",
    "methods": "methodology",
    "method": "methodology",
    "materials and methods": "methodology",
    "proposed method": "methodology",
    "proposed methodology": "methodology",
    "proposed approach": "methodology",
    "approach": "methodology",
    "system architecture": "methodology",
    "system design": "system_design",
    "implementation": "implementation",
    "experimental setup": "experimental_setup",
    "design and implementation": "methodology",
    "results": "results",
    "experimental results": "results",
    "experiments": "results",
    "evaluation": "results",
    "findings": "results",
    "results and analysis": "results",
    "results and discussion": "results_and_discussion",
    "discussion": "discussion",
    "analysis and discussion": "discussion",
    "limitations and discussion": "discussion",
    "conclusion": "conclusion",
    "conclusions": "conclusion",
    "conclusion and future work": "conclusion",
    "conclusions and future work": "conclusion",
    "summary and conclusion": "conclusion",
    "future work": "future_work",
    "references": "references",
    "bibliography": "references",
    "works cited": "references",
    "literature cited": "references",
    "acknowledgements": "acknowledgements",
    "acknowledgments": "acknowledgements",
    "acknowledgement": "acknowledgements",
    "acknowledgment": "acknowledgements",
    "funding": "acknowledgements",
}

_NUMBER_PREFIX_RE = re.compile(
    r"^(?:section\s+)?(?:\d+(?:\.\d+)*\s*\.?|[IVX]+\s*\.|[A-Z]\s*\.)\s+",
    re.IGNORECASE,
)
_INLINE_ABSTRACT_RE = re.compile(r"^abstract\s*(?:[\u2014\u2013\-:]|\.{1,2})\s*(.+)$", re.IGNORECASE)
_LETTER_SUBSECTION_RE = re.compile(r"^[A-Z]\s*\.\s+\S")
_DECIMAL_SUBSECTION_RE = re.compile(r"^\d+\.\d+(?:\.\d+)*\.?\s+\S")
_NUMBERED_ITEM_RE = re.compile(r"^\d+\.\s+\S")


def _strip_heading_numbering(text: str) -> str:
    stripped = _NUMBER_PREFIX_RE.sub("", text.strip())
    return re.sub(r"[:.\-]+$", "", stripped).strip()


def _canonicalize_heading(text: str, *, is_top_level: bool = True) -> tuple[str | None, str]:
    cleaned = _strip_heading_numbering(text).lower()
    cleaned = normalize_whitespace(cleaned)
    if cleaned in SECTION_ALIASES:
        return SECTION_ALIASES[cleaned], "detected"
    # Never apply loose prefix/suffix substring matching to subsections (level >= 2)
    if is_top_level:
        for alias, canonical in SECTION_ALIASES.items():
            if cleaned.startswith(f"{alias} ") or cleaned.endswith(f" {alias}"):
                return canonical, "uncertain"
    return None, "uncertain"


def _detect_heading_candidate(
    paragraph: dict[str, Any],
    *,
    inside_section: bool = False,
) -> tuple[bool, int, str, str | None]:
    """Return (is_heading, level, confidence, inline_body_text) from Word style or hierarchy heuristic."""
    text = (paragraph.get("text") or "").strip()
    if not text:
        return False, 1, "low", None

    style_lower = (paragraph.get("style") or "").strip().lower()

    # Inline IEEE-style "Abstract— ..." or first paragraph with Abstract style
    inline_abs = _INLINE_ABSTRACT_RE.match(text)
    if inline_abs:
        return True, 1, "high", inline_abs.group(1).strip()

    if paragraph.get("is_heading"):
        level = paragraph.get("heading_level")
        lvl_int = int(level) if isinstance(level, int) and level > 0 else 1
        if _LETTER_SUBSECTION_RE.match(text) and lvl_int == 1:
            lvl_int = 2
        elif _DECIMAL_SUBSECTION_RE.match(text):
            lvl_int = max(lvl_int, text.split()[0].rstrip(".").count(".") + 1)
        return True, lvl_int, "high", None

    if style_lower == "abstract" and not inside_section:
        return True, 1, "high", text

    words = text.split()
    if len(words) > 12 or len(text) > 100:
        return False, 1, "low", None

    # Lettered subsections like "A. Experimental Setup:" or "B . Requirement - Developer Matching Results :"
    # Note: "I. Literature Review" is Roman numeral I (top-level) when it matches a known top-level section.
    if _LETTER_SUBSECTION_RE.match(text) and not text.endswith("."):
        if re.match(r"^I\s*\.\s+", text) and _canonicalize_heading(text, is_top_level=True)[1] == "detected":
            return True, 1, "medium", None
        return True, 2, "medium", None

    # Dotted decimal subsections like "2.1 Dataset" or "2.1.1 Preprocessing"
    if _DECIMAL_SUBSECTION_RE.match(text) and not text.endswith("."):
        lvl = text.split()[0].rstrip(".").count(".") + 1
        return True, lvl, "medium", None

    # Unstyled exact top-level alias match (e.g. "Abstract", "References", "1. Introduction")
    canonical, status_c = _canonicalize_heading(text, is_top_level=True)
    if canonical is not None and status_c == "detected" and not text.endswith("."):
        return True, 1, "medium", None

    # Top-level numbered heading (e.g. "1. Introduction" or "I. INTRODUCTION") when not a bare list item
    if not inside_section and _NUMBERED_ITEM_RE.match(text) and not text.endswith(".") and words[-1][0].isalpha():
        return True, 1, "medium", None

    return False, 1, "low", None


def analyze_structure_and_sections(
    extracted_content: dict[str, Any],
    *,
    expected_sections: tuple[str, ...] = EXPECTED_CORE_SECTIONS,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """
    Run Module A (Paper Structure Analysis) and Module B (Section Content Analysis).

    Returns (structure_result, section_result, findings).
    """
    paragraphs: list[dict[str, Any]] = extracted_content.get("paragraphs", [])
    tables: list[dict[str, Any]] = extracted_content.get("tables", [])
    findings: list[dict[str, Any]] = []

    detected_sections: list[dict[str, Any]] = []
    current_section: dict[str, Any] | None = None
    pre_section_paragraphs: list[dict[str, Any]] = []

    for para in paragraphs:
        p_idx = para.get("index", 0)
        text = (para.get("text") or "").strip()
        is_heading, level, confidence, inline_body = _detect_heading_candidate(
            para,
            inside_section=current_section is not None,
        )

        # Keep subsequent 'Abstract' style paragraphs inside the active abstract section
        if (
            current_section is not None
            and current_section["canonical_type"] == "abstract"
            and (para.get("style") or "").strip().lower() == "abstract"
            and not _INLINE_ABSTRACT_RE.match(text)
        ):
            is_heading = False

        if is_heading:
            is_top_level = level == 1
            canonical, extraction_status = _canonicalize_heading(
                "Abstract" if inline_body is not None and text.lower().startswith("abstract") else text,
                is_top_level=is_top_level,
            )
            if current_section is not None:
                current_section["end_paragraph_index"] = p_idx - 1
            parent_id: str | None = None
            if level > 1:
                for prev in reversed(detected_sections):
                    if prev["level"] < level:
                        parent_id = prev["section_id"]
                        break
            initial_paras = (
                [{"index": p_idx, "text": inline_body, "style": para.get("style")}]
                if inline_body
                else []
            )
            current_section = {
                "section_id": f"sec-{len(detected_sections) + 1}",
                "heading_text": "Abstract" if (inline_body is not None and text.lower().startswith("abstract")) else text,
                "canonical_type": canonical or "other",
                "level": level,
                "is_top_level": is_top_level,
                "parent_section_id": parent_id,
                "confidence": confidence,
                "extraction_status": extraction_status if canonical else "uncertain",
                "start_paragraph_index": p_idx,
                "end_paragraph_index": p_idx,
                "paragraphs": initial_paras,
            }
            detected_sections.append(current_section)
        else:
            if current_section is None:
                if text:
                    pre_section_paragraphs.append(para)
            else:
                current_section["end_paragraph_index"] = p_idx
                current_section["paragraphs"].append(para)

    # Module A: Expected sections, top-level duplicates, top-level order anomalies
    seen_top_level: dict[str, list[dict[str, Any]]] = {}
    for sec in detected_sections:
        if not sec["is_top_level"]:
            continue
        ctype = sec["canonical_type"]
        if ctype != "other":
            seen_top_level.setdefault(ctype, []).append(sec)

    expected_status: dict[str, str] = {}
    missing_core: list[str] = []
    for req in expected_sections:
        matches = list(seen_top_level.get(req, []))
        if req in ("results", "discussion") and "results_and_discussion" in seen_top_level:
            matches.extend(seen_top_level["results_and_discussion"])
        if req == "methodology" and not matches and "system_design" in seen_top_level:
            matches.extend(seen_top_level["system_design"])
        if req == "results" and not matches:
            for sub in detected_sections:
                if sub["canonical_type"] in ("results", "results_and_discussion"):
                    matches.append(sub)
        if not matches:
            expected_status[req] = "potentially_missing"
            missing_core.append(req)
        elif all(m["extraction_status"] == "uncertain" for m in matches):
            expected_status[req] = "uncertain"
        else:
            expected_status[req] = "detected"

    for opt in OPTIONAL_SECTIONS:
        matches = list(seen_top_level.get(opt, []))
        if opt == "related_work" and "background" in seen_top_level:
            matches.extend(seen_top_level["background"])
        if opt == "discussion" and "results_and_discussion" in seen_top_level:
            matches.extend(seen_top_level["results_and_discussion"])
        if not matches:
            expected_status[opt] = "not_detected"
        elif all(m["extraction_status"] == "uncertain" for m in matches):
            expected_status[opt] = "uncertain"
        else:
            expected_status[opt] = "detected"

    duplicate_sections = [
        ctype
        for ctype, secs in seen_top_level.items()
        if len(secs) > 1
    ]

    order_anomalies: list[dict[str, Any]] = []
    last_rank = -1
    last_name = ""
    for sec in detected_sections:
        if not sec["is_top_level"]:
            continue
        ctype = sec["canonical_type"]
        if ctype in CANONICAL_ORDER_RANKS:
            rank = CANONICAL_ORDER_RANKS[ctype]
            if rank < last_rank:
                order_anomalies.append(
                    {
                        "section_id": sec["section_id"],
                        "heading_text": sec["heading_text"],
                        "canonical_type": ctype,
                        "previous_section": last_name,
                        "reason": f"Top-level section '{ctype}' appears after '{last_name}', which differs from typical academic ordering.",
                    }
                )
            else:
                last_rank = rank
                last_name = ctype

    # Findings for Module A
    if not detected_sections:
        findings.append(
            {
                "module_name": "structure",
                "finding_id": "struct-no-headings",
                "status": "ISSUE",
                "severity": "high",
                "short_description": "No section headings were detected in the manuscript.",
                "detailed_explanation": "Neither Word heading styles nor numbered/canonical section headings were detected.",
                "evidence": [],
                "location": "Document",
                "confidence": "medium",
                "limitations": "Unstyled custom headings that do not match common academic names may not be recognized.",
                "suggested_action": "Apply standard Word Heading styles (Heading 1, Heading 2) or clear section titles.",
            }
        )
    else:
        if missing_core:
            findings.append(
                {
                    "module_name": "structure",
                    "finding_id": "struct-missing-core-sections",
                    "status": "WARNING",
                    "severity": "medium",
                    "short_description": f"Potentially missing standard sections: {', '.join(missing_core)}.",
                    "detailed_explanation": "One or more common academic paper sections were not detected by heading matching.",
                    "evidence": [s["heading_text"] for s in detected_sections[:10]],
                    "location": "Document outline",
                    "confidence": "medium",
                    "limitations": "Papers using non-standard section titles may appear as potentially missing.",
                    "suggested_action": "Verify whether the expected sections are present or merged under alternative headings.",
                }
            )
        else:
            findings.append(
                {
                    "module_name": "structure",
                    "finding_id": "struct-core-sections-present",
                    "status": "PASS",
                    "severity": "info",
                    "short_description": "All expected core academic sections were detected.",
                    "detailed_explanation": "Abstract, Introduction, Methodology, Results, Conclusion, and References were identified.",
                    "evidence": [
                        f"{s['heading_text']} ({s['canonical_type']})"
                        for s in detected_sections
                        if s["canonical_type"] in expected_sections
                    ],
                    "location": "Document outline",
                    "confidence": "high",
                    "limitations": "Detection is based on heading text and style rather than semantic content validation.",
                    "suggested_action": None,
                }
            )

        for dup in duplicate_sections:
            dup_headings = [s["heading_text"] for s in seen_top_level[dup]]
            findings.append(
                {
                    "module_name": "structure",
                    "finding_id": f"struct-duplicate-{dup}",
                    "status": "ISSUE",
                    "severity": "medium",
                    "short_description": f"Duplicate '{dup}' sections detected ({len(dup_headings)} occurrences).",
                    "detailed_explanation": f"Multiple headings mapped to '{dup}': {', '.join(dup_headings)}.",
                    "evidence": dup_headings,
                    "location": ", ".join(s["section_id"] for s in seen_top_level[dup]),
                    "confidence": "medium",
                    "limitations": "Subsections sharing a parent keyword may occasionally be flagged.",
                    "suggested_action": f"Consolidate or rename duplicate '{dup}' headings.",
                }
            )

        for anomaly in order_anomalies:
            findings.append(
                {
                    "module_name": "structure",
                    "finding_id": f"struct-order-{anomaly['section_id']}",
                    "status": "WARNING",
                    "severity": "low",
                    "short_description": f"Unusual section order for '{anomaly['heading_text']}'.",
                    "detailed_explanation": anomaly["reason"],
                    "evidence": [anomaly["heading_text"], anomaly["previous_section"]],
                    "location": anomaly["section_id"],
                    "confidence": "medium",
                    "limitations": "Some venues intentionally place Methods after Results & Discussion.",
                    "suggested_action": "Confirm section ordering matches target conference guidelines.",
                }
            )

    # Module B: Section Content Analysis
    section_analyses: list[dict[str, Any]] = []
    empty_sections: list[str] = []
    short_sections: list[str] = []
    hierarchy_issues: list[dict[str, Any]] = []
    misplaced_content: list[dict[str, Any]] = []

    seen_paragraphs_map: dict[str, list[dict[str, Any]]] = {}
    for p in pre_section_paragraphs:
        norm = normalize_whitespace(p.get("text", "")).lower()
        if count_words(norm) >= 6:
            seen_paragraphs_map.setdefault(norm, []).append(
                {"paragraph_index": p.get("index"), "section": "Preamble / Before First Heading"}
            )

    prev_level = 0
    seen_references = False
    parent_ids_with_children = {
        s["parent_section_id"] for s in detected_sections if s.get("parent_section_id")
    }
    tables_by_section: dict[str, int] = {}
    for tbl in tables:
        sec_name = (tbl.get("section") or "").strip()
        if sec_name:
            tables_by_section[sec_name] = tables_by_section.get(sec_name, 0) + 1

    for sec in detected_sections:
        sec_paras = [p for p in sec["paragraphs"] if (p.get("text") or "").strip()]
        full_text = " ".join((p.get("text") or "").strip() for p in sec_paras)
        p_count = len(sec_paras)
        w_count = count_words(full_text)
        has_subsections = sec["section_id"] in parent_ids_with_children
        sec_tables = tables_by_section.get(sec["heading_text"].strip(), 0)
        has_non_text_content = sec_tables > 0 or any(
            re.search(r"^(?:Figure|Fig\.?|Table|Tab\.?)\s+\d", (p.get("text") or "").strip(), re.I)
            or "=" in (p.get("text") or "")
            for p in sec_paras
        )
        is_empty = (p_count == 0 or w_count == 0) and not has_subsections and not has_non_text_content
        is_short = (
            not is_empty
            and sec["is_top_level"]
            and not has_subsections
            and w_count < 25
            and sec["canonical_type"] not in ("abstract", "references", "acknowledgements")
        )

        if is_empty and sec["canonical_type"] != "references":
            empty_sections.append(sec["heading_text"])
        elif is_short:
            short_sections.append(sec["heading_text"])

        level = sec["level"]
        if prev_level > 0 and level - prev_level > 1:
            hierarchy_issues.append(
                {
                    "section_id": sec["section_id"],
                    "heading_text": sec["heading_text"],
                    "previous_level": prev_level,
                    "current_level": level,
                }
            )
        prev_level = level

        if seen_references and sec["canonical_type"] not in ("references", "acknowledgements", "other"):
            misplaced_content.append(
                {
                    "section_id": sec["section_id"],
                    "heading_text": sec["heading_text"],
                    "reason": "Main paper section appears after References.",
                }
            )
        if sec["canonical_type"] == "references":
            seen_references = True

        for p in sec_paras:
            norm = normalize_whitespace(p.get("text", "")).lower()
            if count_words(norm) >= 6:
                seen_paragraphs_map.setdefault(norm, []).append(
                    {"paragraph_index": p.get("index"), "section": sec["heading_text"]}
                )

        first_sentence = split_sentences(full_text)[0] if full_text else None
        section_analyses.append(
            {
                "section_id": sec["section_id"],
                "heading_text": sec["heading_text"],
                "canonical_type": sec["canonical_type"],
                "level": level,
                "paragraph_count": p_count,
                "word_count": w_count,
                "is_empty": is_empty,
                "is_unusually_short": is_short,
                "deterministic_preview": first_sentence,
            }
        )

    repeated_paragraphs = [
        {
            "text_preview": text[:160],
            "occurrences": locs,
        }
        for text, locs in seen_paragraphs_map.items()
        if len(locs) > 1
    ]

    if empty_sections:
        findings.append(
            {
                "module_name": "section_content",
                "finding_id": "sec-empty-sections",
                "status": "ISSUE",
                "severity": "medium",
                "short_description": f"Empty sections detected: {', '.join(empty_sections)}.",
                "detailed_explanation": "Sections have a heading but zero extractable body paragraphs.",
                "evidence": empty_sections,
                "location": ", ".join(empty_sections),
                "confidence": "high",
                "limitations": "Content inside text boxes or unsupported XML objects may not appear as paragraphs.",
                "suggested_action": "Add section content or remove unused placeholder headings.",
            }
        )

    if short_sections:
        findings.append(
            {
                "module_name": "section_content",
                "finding_id": "sec-short-sections",
                "status": "WARNING",
                "severity": "low",
                "short_description": f"Unusually short sections (<25 words): {', '.join(short_sections)}.",
                "detailed_explanation": "These sections contain very little text and may be incomplete.",
                "evidence": short_sections,
                "location": ", ".join(short_sections),
                "confidence": "medium",
                "limitations": "Short transitional sections with subsections immediately following can trigger this check.",
                "suggested_action": "Review whether the flagged sections are complete.",
            }
        )

    if repeated_paragraphs:
        findings.append(
            {
                "module_name": "section_content",
                "finding_id": "sec-repeated-paragraphs",
                "status": "WARNING",
                "severity": "medium",
                "short_description": f"Detected {len(repeated_paragraphs)} repeated paragraph(s).",
                "detailed_explanation": "Identical normalized paragraphs (>=6 words) appear multiple times in the manuscript.",
                "evidence": [rp["text_preview"] for rp in repeated_paragraphs[:5]],
                "location": "Multiple sections",
                "confidence": "high",
                "limitations": "Intentional boilerplate statements repeated verbatim will also be flagged.",
                "suggested_action": "Remove unintended duplicate paragraphs.",
            }
        )

    if hierarchy_issues:
        findings.append(
            {
                "module_name": "section_content",
                "finding_id": "sec-hierarchy-jumps",
                "status": "WARNING",
                "severity": "low",
                "short_description": f"Detected {len(hierarchy_issues)} heading hierarchy jump(s).",
                "detailed_explanation": "A subheading skipped one or more heading levels (e.g., Heading 1 directly to Heading 3).",
                "evidence": [h["heading_text"] for h in hierarchy_issues],
                "location": ", ".join(h["section_id"] for h in hierarchy_issues),
                "confidence": "high",
                "limitations": "Depends on Word heading levels or numbered prefix depth.",
                "suggested_action": "Use sequential heading levels (H1 -> H2 -> H3).",
            }
        )

    if misplaced_content:
        findings.append(
            {
                "module_name": "section_content",
                "finding_id": "sec-misplaced-after-references",
                "status": "WARNING",
                "severity": "medium",
                "short_description": "Core paper section(s) appear after References.",
                "detailed_explanation": "Sections typically belonging to the main body were detected after the References heading.",
                "evidence": [m["heading_text"] for m in misplaced_content],
                "location": ", ".join(m["section_id"] for m in misplaced_content),
                "confidence": "medium",
                "limitations": "Appendices placed after References are not always distinguishable without explicit 'Appendix' labels.",
                "suggested_action": "Ensure main body sections precede References.",
            }
        )

    structure_result = {
        "sections": [
            {k: v for k, v in sec.items() if k != "paragraphs"}
            for sec in detected_sections
        ],
        "expected_sections_status": expected_status,
        "duplicate_sections": duplicate_sections,
        "order_anomalies": order_anomalies,
        "total_sections_detected": len(detected_sections),
    }

    section_result = {
        "section_analyses": section_analyses,
        "preamble_paragraph_count": len(pre_section_paragraphs),
        "repeated_paragraphs": repeated_paragraphs,
        "hierarchy_issues": hierarchy_issues,
        "potentially_misplaced_content": misplaced_content,
    }

    return structure_result, section_result, findings
