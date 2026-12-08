import io
import zipfile

from PIL import Image

from app.modules.figures_tables import analyze_figures_tables_and_crossrefs


def _make_docx_with_png_bytes() -> bytes:
    img_buf = io.BytesIO()
    Image.new("RGB", (120, 80), color=(255, 0, 0)).save(img_buf, format="PNG")
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<document/>")
        zf.writestr("word/media/image1.png", img_buf.getvalue())
    return zip_buf.getvalue()


def test_valid_figures_tables_and_matching_cross_references() -> None:
    content = {
        "paragraphs": [
            {"index": 0, "text": "As shown in Figure 1 and Table 1, accuracy improved."},
            {"index": 1, "text": "Figure 1: System architecture diagram."},
            {"index": 2, "text": "Table 1: Evaluation metrics across datasets."},
        ],
        "tables": [
            {"index": 0, "num_rows": 2, "num_cols": 2, "rows": [["Metric", "Val"], ["F1", "0.9"]]},
        ],
        "ordered_blocks": [
            {"order": 0, "block_type": "paragraph", "index": 0},
            {"order": 1, "block_type": "paragraph", "index": 1},
            {"order": 2, "block_type": "paragraph", "index": 2},
            {"order": 3, "block_type": "table", "index": 0},
        ],
        "structure": {"embedded_image_count": 1},
        "warnings": [],
    }
    fig_res, xref_res, findings = analyze_figures_tables_and_crossrefs(
        content,
        raw_docx_bytes=_make_docx_with_png_bytes(),
    )
    assert fig_res["embedded_image_count"] == 1
    assert fig_res["embedded_images"][0]["width_px"] == 120
    assert fig_res["embedded_images"][0]["height_px"] == 80
    assert xref_res["summary"]["passed"] == 2
    assert xref_res["summary"]["issues"] == 0
    assert any(f["finding_id"] == "xref-all-matched" and f["status"] == "PASS" for f in findings)


def test_missing_targets_unreferenced_duplicate_and_unsupported_objects() -> None:
    content = {
        "paragraphs": [
            {"index": 0, "text": "See Figure 99 and Table 5 for details."},
            {"index": 1, "text": "Figure 1: First caption."},
            {"index": 2, "text": "Figure 1: Duplicate caption."},
            {"index": 3, "text": "Table 1: Unreferenced table."},
        ],
        "tables": [
            {"index": 0, "num_rows": 1, "num_cols": 1, "rows": [[""]]},
        ],
        "ordered_blocks": [],
        "structure": {"embedded_image_count": 3},
        "warnings": ["Detected Office Math equations (m:oMath); full semantic handling is deferred."],
    }
    fig_res, xref_res, findings = analyze_figures_tables_and_crossrefs(content)
    assert "1" in fig_res["duplicate_figure_numbers"]
    assert "1" in xref_res["unreferenced_figures"]
    assert "1" in xref_res["unreferenced_tables"]
    assert xref_res["summary"]["issues"] == 2
    assert any(f["finding_id"] == "xref-missing-targets" and f["status"] == "ISSUE" for f in findings)
    assert any(f["finding_id"] == "fig-duplicate-numbering" and f["status"] == "ISSUE" for f in findings)
    assert any(f["finding_id"] == "fig-unsupported-objects" and f["status"] == "UNKNOWN" for f in findings)
    assert any(f["finding_id"] == "tbl-empty-or-unusual" for f in findings)


def test_unknown_status_when_images_exist_without_captions() -> None:
    content = {
        "paragraphs": [
            {"index": 0, "text": "Refer to Fig. 1 for the plot."},
        ],
        "tables": [],
        "ordered_blocks": [],
        "structure": {"embedded_image_count": 1},
        "warnings": [],
    }
    _, xref_res, findings = analyze_figures_tables_and_crossrefs(content)
    assert xref_res["summary"]["unknown"] == 1
    assert any(f["finding_id"] == "xref-unknown-targets" and f["status"] == "UNKNOWN" for f in findings)
