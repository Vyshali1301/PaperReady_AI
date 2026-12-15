from evaluation.run_evaluation import run_full_evaluation


def test_reproducible_research_evaluation_harness() -> None:
    report = run_full_evaluation()

    assert report["dataset_summary"]["total_manuscript_cases"] == 6
    assert report["dataset_summary"]["docx_cases"] == 3
    assert report["dataset_summary"]["pdf_cases"] == 3

    mods = report["module_metrics"]
    assert mods["structure"]["f1"] is not None and mods["structure"]["f1"] >= 0.9
    assert mods["cross_references"]["f1"] is not None and mods["cross_references"]["f1"] >= 0.5
    assert mods["citations"]["f1"] is not None and mods["citations"]["f1"] >= 0.5
    assert mods["ai_writing"]["status"] == "NOT_EVALUATED"
    assert mods["image_analysis"]["status"] == "UNSUPPORTED"

    ann = report["anchoring_and_annotation_metrics"]
    assert ann["anchor_match_accuracy"] == 1.0
    assert ann["annotation_placement_accuracy"] is not None and ann["annotation_placement_accuracy"] >= 0.85
    assert ann["report_only_preservation_rate"] == 1.0
    assert ann["scanned_page_protected"] is True

    conf = report["conference_evaluation"]
    assert conf["checks_passed"] >= 5
