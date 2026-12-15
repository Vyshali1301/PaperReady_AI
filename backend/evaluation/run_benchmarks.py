"""
Performance, memory, and concurrency benchmark script for PaperReady AI (Phase 7).

Uses disposable in-memory 20-page PDF and 20-section DOCX fixtures.
Never modifies backend/storage/ or existing user documents.
"""

from concurrent.futures import ThreadPoolExecutor
import io
import json
import time
import tracemalloc
from typing import Any

from docx import Document
from fastapi.testclient import TestClient
import pymupdf

from app.main import app
from app.modules.annotations import AnnotationInput, generate_annotated_docx, generate_annotated_pdf, match_finding_to_document
from app.modules.citations import analyze_citations_and_references
from app.modules.document.extractor import extract_docx_content
from app.modules.document.pdf_extractor import extract_pdf_content
from app.modules.figures_tables import analyze_figures_tables_and_crossrefs
from app.modules.structure import analyze_structure_and_sections
from app.services.anchor_service import _extract_finding_excerpt_and_hints


def _build_large_docx(sections: int = 20) -> bytes:
    d = Document()
    d.add_heading("Abstract", level=1)
    d.add_paragraph("Benchmark abstract for twenty-section DOCX evaluation.")
    for i in range(1, sections + 1):
        d.add_heading(f"{i}. Section {i}", level=1)
        for j in range(1, 5):
            d.add_paragraph(
                f"Section {i} paragraph {j} discusses experimental validation and cites [1]."
            )
    d.add_paragraph("See Figure 99 for missing benchmark target and citation [999].")
    d.add_heading("References", level=1)
    d.add_paragraph("[1] Benchmark Author (2025). Paper Title. Conf.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _build_large_pdf(pages: int = 20) -> bytes:
    pdf = pymupdf.open()
    for i in range(1, pages + 1):
        p = pdf.new_page(width=595, height=842)
        if i == 1:
            p.insert_text((72, 72), "Abstract")
            p.insert_text((72, 100), "Benchmark abstract for 20-page PDF evaluation.")
        elif i == pages:
            p.insert_text((72, 72), "References")
            p.insert_text((72, 100), "[1] Benchmark Author (2025). Paper Title. Conf.")
        else:
            p.insert_text((72, 72), f"{i}. Section {i}")
            p.insert_text((72, 100), f"Page {i} discusses Figure 99 and citation [999] with [1].")
    raw = pdf.tobytes()
    pdf.close()
    return raw


def run_benchmarks() -> dict[str, Any]:
    docx_bytes = _build_large_docx(20)
    pdf_bytes = _build_large_pdf(20)

    tracemalloc.start()

    # DOCX pipeline timing
    t0 = time.perf_counter()
    docx_ext = extract_docx_content(
        raw_bytes=docx_bytes,
        original_filename="bench_20sec.docx",
        file_size=len(docx_bytes),
    )
    t_docx_ext = time.perf_counter() - t0

    t0 = time.perf_counter()
    s_d, _, sf_d = analyze_structure_and_sections(docx_ext.content)
    _, _, ff_d = analyze_figures_tables_and_crossrefs(docx_ext.content, raw_docx_bytes=docx_bytes)
    _, _, cf_d = analyze_citations_and_references(docx_ext.content, structure_result=s_d)
    t_docx_analysis = time.perf_counter() - t0

    docx_inputs = []
    for f in [*sf_d, *ff_d, *cf_d]:
        ex, sh, ph, rep = _extract_finding_excerpt_and_hints(f)
        cand = match_finding_to_document(
            docx_ext.content,
            finding_id=f["finding_id"],
            analysis_module=f["module_name"],
            issue_category=f["status"],
            severity=f["severity"],
            excerpt=None if rep else ex,
            source_format="docx",
            section_hint=sh,
            paragraph_index_hint=ph,
        )
        docx_inputs.append(
            AnnotationInput(
                anchor_id=None,
                finding_id=f["finding_id"],
                analysis_module=f["module_name"],
                title=f["short_description"],
                explanation=f["detailed_explanation"],
                evidence=None,
                suggested_action=f.get("suggested_action"),
                severity=f["severity"],
                finding_status=f["status"],
                matching_method=cand.matching_method,
                matching_confidence=cand.matching_confidence,
                paragraph_index=cand.paragraph_index,
                table_index=cand.table_index,
                table_row_index=cand.table_row_index,
                table_col_index=cand.table_col_index,
                char_start=cand.char_start,
                char_end=cand.char_end,
                exact_excerpt=cand.exact_excerpt,
            )
        )
    t0 = time.perf_counter()
    docx_ann_res = generate_annotated_docx(docx_bytes, docx_inputs)
    t_docx_annotate = time.perf_counter() - t0

    # PDF pipeline timing
    t0 = time.perf_counter()
    pdf_ext = extract_pdf_content(
        raw_bytes=pdf_bytes,
        original_filename="bench_20page.pdf",
        file_size=len(pdf_bytes),
    )
    t_pdf_ext = time.perf_counter() - t0

    t0 = time.perf_counter()
    s_p, _, sf_p = analyze_structure_and_sections(pdf_ext.content)
    _, _, ff_p = analyze_figures_tables_and_crossrefs(pdf_ext.content)
    _, _, cf_p = analyze_citations_and_references(pdf_ext.content, structure_result=s_p)
    t_pdf_analysis = time.perf_counter() - t0

    pdf_inputs = []
    for f in [*sf_p, *ff_p, *cf_p]:
        ex, sh, ph, rep = _extract_finding_excerpt_and_hints(f)
        cand = match_finding_to_document(
            pdf_ext.content,
            finding_id=f["finding_id"],
            analysis_module=f["module_name"],
            issue_category=f["status"],
            severity=f["severity"],
            excerpt=None if rep else ex,
            source_format="pdf",
            section_hint=sh,
            paragraph_index_hint=ph,
        )
        pdf_inputs.append(
            AnnotationInput(
                anchor_id=None,
                finding_id=f["finding_id"],
                analysis_module=f["module_name"],
                title=f["short_description"],
                explanation=f["detailed_explanation"],
                evidence=None,
                suggested_action=f.get("suggested_action"),
                severity=f["severity"],
                finding_status=f["status"],
                matching_method=cand.matching_method,
                matching_confidence=cand.matching_confidence,
                paragraph_index=cand.paragraph_index,
                table_index=cand.table_index,
                table_row_index=cand.table_row_index,
                table_col_index=cand.table_col_index,
                char_start=cand.char_start,
                char_end=cand.char_end,
                exact_excerpt=cand.exact_excerpt,
                page_number=cand.page_number,
                block_index=cand.block_index,
                bbox=cand.bbox,
            )
        )
    t0 = time.perf_counter()
    pdf_ann_res = generate_annotated_pdf(
        pdf_bytes,
        pdf_inputs,
        extracted_content=pdf_ext.content,
    )
    t_pdf_annotate = time.perf_counter() - t0

    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # Concurrent GET stability check (16 parallel requests across 8 workers)
    client = TestClient(app)

    def _hit(path: str) -> int:
        return client.get(path).status_code

    paths = ["/health", "/api/v1/system/status"] * 8
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(_hit, paths))
    t_concurrent = time.perf_counter() - t0

    return {
        "docx_20_sections": {
            "input_bytes": len(docx_bytes),
            "extraction_seconds": round(t_docx_ext, 4),
            "analysis_seconds": round(t_docx_analysis, 4),
            "annotation_seconds": round(t_docx_annotate, 4),
            "applied_annotations": docx_ann_res.applied_count,
        },
        "pdf_20_pages": {
            "input_bytes": len(pdf_bytes),
            "page_count": len(pdf_ext.content.get("pages", [])),
            "extraction_seconds": round(t_pdf_ext, 4),
            "analysis_seconds": round(t_pdf_analysis, 4),
            "annotation_seconds": round(t_pdf_annotate, 4),
            "applied_annotations": pdf_ann_res.applied_count,
        },
        "peak_traced_memory_mb": round(peak_bytes / (1024 * 1024), 2),
        "concurrent_requests": {
            "total_requests": len(paths),
            "workers": 8,
            "all_200": all(s == 200 for s in statuses),
            "elapsed_seconds": round(t_concurrent, 4),
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_benchmarks(), indent=2))
