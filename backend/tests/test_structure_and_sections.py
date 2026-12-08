from app.modules.structure import analyze_structure_and_sections


def _make_content(items: list[tuple[str, bool, int | None]]) -> dict:
    paragraphs = []
    for idx, (text, is_h, lvl) in enumerate(items):
        paragraphs.append(
            {
                "index": idx,
                "text": text,
                "style": f"Heading {lvl}" if is_h and lvl else "Normal",
                "is_heading": is_h,
                "heading_level": lvl,
            }
        )
    return {"paragraphs": paragraphs}


def test_standard_paper_structure_detected_cleanly() -> None:
    content = _make_content(
        [
            ("Abstract", True, 1),
            ("This paper presents a conference-ready analysis pipeline with thirty words of clear explanation for researchers preparing manuscripts.", False, None),
            ("1. Introduction", True, 1),
            ("Research manuscripts often fail formatting and structural checks prior to peer review at major conferences.", False, None),
            ("2. Methodology", True, 1),
            ("We implement deterministic parsers and modular checks over extracted document trees.", False, None),
            ("3. Results", True, 1),
            ("Evaluation demonstrates accurate detection across controlled test fixtures.", False, None),
            ("4. Conclusion", True, 1),
            ("We conclude with a modular foundation for future phases.", False, None),
            ("References", True, 1),
            ("[1] Doe, J. (2023). Paper Analysis. Conf.", False, None),
        ]
    )
    struct_res, sec_res, findings = analyze_structure_and_sections(content)
    assert struct_res["expected_sections_status"]["abstract"] == "detected"
    assert struct_res["expected_sections_status"]["methodology"] == "detected"
    assert struct_res["expected_sections_status"]["references"] == "detected"
    assert struct_res["duplicate_sections"] == []
    assert any(f["finding_id"] == "struct-core-sections-present" and f["status"] == "PASS" for f in findings)
    assert len(sec_res["section_analyses"]) == 6


def test_alternative_headings_and_missing_sections() -> None:
    content = _make_content(
        [
            ("Summary", False, None),  # unstyled alias for abstract
            ("A concise summary of the work.", False, None),
            ("I. Literature Review", False, None),
            ("Prior work is reviewed here in detail with sufficient words to pass short section checks.", False, None),
            ("Proposed Approach", True, 1),
            ("Our proposed approach uses deterministic rules.", False, None),
        ]
    )
    struct_res, _, findings = analyze_structure_and_sections(content)
    assert struct_res["expected_sections_status"]["abstract"] == "detected"
    assert struct_res["expected_sections_status"]["related_work"] == "detected"
    assert struct_res["expected_sections_status"]["methodology"] == "detected"
    assert struct_res["expected_sections_status"]["results"] == "potentially_missing"
    assert any(f["finding_id"] == "struct-missing-core-sections" for f in findings)


def test_duplicate_sections_unusual_order_empty_short_repeated_and_hierarchy() -> None:
    repeated = "This exact sentence is repeated verbatim across multiple sections to verify duplicate detection."
    content = _make_content(
        [
            ("Conclusion", True, 1),
            ("Too short.", False, None),
            ("Introduction", True, 1),
            (repeated, False, None),
            ("1.1.1 Deep Subheading", True, 3),  # hierarchy jump 1 -> 3
            (repeated, False, None),
            ("Empty Section", True, 1),
            ("Introduction", True, 1),  # duplicate
            ("Another body paragraph.", False, None),
        ]
    )
    struct_res, sec_res, findings = analyze_structure_and_sections(content)
    assert "introduction" in struct_res["duplicate_sections"]
    assert len(struct_res["order_anomalies"]) >= 1
    assert len(sec_res["repeated_paragraphs"]) == 1
    assert len(sec_res["hierarchy_issues"]) == 1
    assert any(f["finding_id"] == "sec-empty-sections" for f in findings)
    assert any(f["finding_id"] == "sec-short-sections" for f in findings)
    assert any(f["finding_id"] == "sec-repeated-paragraphs" for f in findings)
    assert any(f["finding_id"] == "sec-hierarchy-jumps" for f in findings)
