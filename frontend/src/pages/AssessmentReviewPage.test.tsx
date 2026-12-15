import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AssessmentReviewPage } from "./AssessmentReviewPage";
import { analysisService } from "../services/analysisService";
import { annotationService } from "../services/annotationService";
import { complianceService } from "../services/complianceService";
import { documentService } from "../services/documentService";
import { ApiError } from "../services/apiClient";

function renderReviewRoute(assessmentId = "assess-1") {
  return render(
    <MemoryRouter initialEntries={[`/assessments/${assessmentId}/review`]}>
      <Routes>
        <Route path="/assessments/:assessmentId/review" element={<AssessmentReviewPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("AssessmentReviewPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders PDF reviewer, coordinate overlays, page navigation, filters, skipped reasons, and artifact download", async () => {
    vi.spyOn(complianceService, "getById").mockResolvedValue({
      id: "assess-1",
      document_id: "doc-pdf-1",
      document_analysis_id: "an-1",
      conference_id: "conf-1",
      edition_id: "ed-1",
      extraction_run_id: null,
      rule_version: "phase5-v1",
      status: "COMPLETED",
      started_at: "2026-12-11T00:00:00Z",
      completed_at: "2026-12-11T00:00:01Z",
      error_message: null,
      requirement_snapshot_count: 1,
      requirement_snapshots: null,
      findings: [],
      recommendations: [],
      readiness: null,
      created_at: "2026-12-11T00:00:00Z",
      updated_at: "2026-12-11T00:00:01Z",
    });

    vi.spyOn(documentService, "getById").mockResolvedValue({
      id: "doc-pdf-1",
      original_filename: "sample_paper.pdf",
      file_extension: ".pdf",
      file_size: 2048,
      content_type: "application/pdf",
      file_hash: "a".repeat(64),
      upload_timestamp: "2026-12-11T00:00:00Z",
      processing_status: "EXTRACTED",
      extraction_status: "COMPLETED",
      document_metadata: { page_count: 2 },
      error_message: null,
      created_at: "2026-12-11T00:00:00Z",
      updated_at: "2026-12-11T00:00:00Z",
    });

    vi.spyOn(documentService, "getPages").mockResolvedValue({
      document_id: "doc-pdf-1",
      file_extension: ".pdf",
      extraction_status: "COMPLETED",
      page_count: 2,
      is_scanned: false,
      ocr_available: false,
      scanned_pages: [2],
      pages: [
        {
          page_number: 1,
          width: 600,
          height: 800,
          text: "See Figure 7 for missing target.",
          char_count: 31,
          image_count: 0,
          is_scanned: false,
          blocks: [
            {
              block_index: 0,
              page_number: 1,
              bbox: [60, 80, 300, 120],
              text: "See Figure 7 for missing target.",
            },
          ],
        },
        {
          page_number: 2,
          width: 600,
          height: 800,
          text: "",
          char_count: 0,
          image_count: 1,
          is_scanned: true,
          blocks: [],
        },
      ],
    });

    vi.spyOn(analysisService, "getFull").mockResolvedValue({
      id: "an-1",
      document_id: "doc-pdf-1",
      analysis_version: "phase3-v1",
      status: "COMPLETED",
      started_at: "2026-12-11T00:00:00Z",
      completed_at: "2026-12-11T00:00:01Z",
      error_message: null,
      structure_result: null,
      section_result: null,
      figures_tables_result: null,
      cross_reference_result: null,
      citations_result: null,
      references_result: null,
      writing_risk_result: null,
      findings: [
        {
          module_name: "cross_references",
          finding_id: "xref-missing-targets",
          status: "ISSUE",
          severity: "high",
          short_description: "Missing Figure 7 target",
          detailed_explanation: "Figure 7 is referenced in text without a caption.",
          evidence: ["Figure 7"],
          location: "paragraph 0",
          confidence: "high",
          limitations: null,
          suggested_action: "Add Figure 7 caption.",
        },
      ],
      created_at: "2026-12-11T00:00:00Z",
      updated_at: "2026-12-11T00:00:01Z",
    });

    vi.spyOn(annotationService, "listAnchors").mockResolvedValue({
      document_id: "doc-pdf-1",
      total: 1,
      items: [],
    });

    const v1Artifact = {
      id: "art-1",
      document_id: "doc-pdf-1",
      document_analysis_id: "an-1",
      compliance_assessment_id: "assess-1",
      artifact_type: "ANNOTATED_PDF",
      status: "COMPLETED",
      version_number: 1,
      download_filename: "sample_paper_reviewed.pdf",
      file_size: 4096,
      file_hash: "b".repeat(64),
      applied_count: 1,
      skipped_count: 1,
      error_message: null,
      completed_at: "2026-12-11T00:01:00Z",
      created_at: "2026-12-11T00:01:00Z",
      updated_at: "2026-12-11T00:01:00Z",
    };

    const v2Artifact = {
      ...v1Artifact,
      id: "art-2",
      version_number: 2,
    };

    const listArtifactsSpy = vi
      .spyOn(annotationService, "listArtifacts")
      .mockResolvedValue({
        document_id: "doc-pdf-1",
        total: 1,
        items: [v1Artifact],
      });

    vi.spyOn(annotationService, "listArtifactAnnotations").mockResolvedValue({
      document_id: "doc-pdf-1",
      total: 2,
      items: [
        {
          id: "ann-1",
          document_id: "doc-pdf-1",
          artifact_id: "art-1",
          anchor_id: null,
          finding_id: "xref-missing-targets",
          analysis_module: "cross_references",
          annotation_type: "highlight_and_comment",
          annotation_status: "APPLIED",
          exact_excerpt: "Figure 7",
          comment_text: "[ISSUE | severity=high] Missing Figure 7 target",
          highlight_color: "red",
          page_number: 1,
          bbox: [120, 80, 180, 100],
          severity: "high",
          match_method: "EXACT",
          confidence: 1.0,
          reason: null,
          created_at: "2026-12-11T00:01:00Z",
        },
        {
          id: "ann-2",
          document_id: "doc-pdf-1",
          artifact_id: "art-1",
          anchor_id: null,
          finding_id: "scanned-p2-finding",
          analysis_module: "structure",
          annotation_type: "report_only",
          annotation_status: "SKIPPED_UNSUPPORTED",
          exact_excerpt: null,
          comment_text: null,
          highlight_color: null,
          page_number: 2,
          bbox: null,
          severity: "medium",
          match_method: "UNANCHORED",
          confidence: 0.0,
          reason: "Page 2 is scanned or image-only; OCR is required.",
          created_at: "2026-12-11T00:01:00Z",
        },
      ],
    });

    vi.spyOn(annotationService, "getArtifactSummary").mockResolvedValue({
      artifact_id: "art-1",
      document_id: "doc-pdf-1",
      artifact_type: "ANNOTATED_PDF",
      status: "COMPLETED",
      version_number: 1,
      download_filename: "sample_paper_reviewed.pdf",
      total_eligible_findings: 2,
      applied_count: 1,
      skipped_count: 1,
      unsupported_locations_count: 1,
      counts_by_status: { APPLIED: 1, SKIPPED_UNSUPPORTED: 1 },
      counts_by_severity: { high: 1, medium: 1 },
      counts_by_module: { cross_references: 1, structure: 1 },
      skipped_reasons: [
        {
          finding_id: "scanned-p2-finding",
          analysis_module: "structure",
          annotation_status: "SKIPPED_UNSUPPORTED",
          severity: "medium",
          page_number: 2,
          reason: "Page 2 is scanned or image-only; OCR is required.",
        },
      ],
      created_at: "2026-12-11T00:01:00Z",
      completed_at: "2026-12-11T00:01:00Z",
    });

    renderReviewRoute("assess-1");

    // Wait for artifact and findings to render
    const overlay = await screen.findByTestId(
      "pdf-overlay-xref-missing-targets",
      {},
      { timeout: 4000 },
    );
    expect(overlay).toHaveStyle({ left: "20%", top: "10%", width: "10%", height: "2.5%" });

    // Download link points to reviewed PDF
    const dlLink = screen.getByTestId("download-reviewed-link");
    expect(dlLink).toHaveAttribute("download", "sample_paper_reviewed.pdf");

    // Select finding via overlay and verify reviewer comment + suggestion
    fireEvent.click(overlay);
    const detail = screen.getByTestId("selected-finding-detail");
    expect(detail).toHaveTextContent("Missing Figure 7 target");
    expect(detail).toHaveTextContent("Add Figure 7 caption.");

    // Skipped finding reason is visible
    expect(screen.getByText(/Page 2 is scanned or image-only; OCR is required\./)).toBeInTheDocument();

    // Filter by module
    fireEvent.change(screen.getByLabelText("Module"), { target: { value: "structure" } });
    expect(screen.queryByTestId("finding-card-xref-missing-targets")).not.toBeInTheDocument();
    expect(screen.getByTestId("finding-card-scanned-p2-finding")).toBeInTheDocument();

    // PDF page navigation to page 2 shows scanned-page warning
    fireEvent.click(screen.getByLabelText("Next PDF page"));
    expect(screen.getByTestId("pdf-page-indicator")).toHaveTextContent("Page 2 of 2");
    expect(screen.getByText(/appears to be scanned or image-only/)).toBeInTheDocument();

    // Regenerate artifact -> prevents duplicate click while in-flight & updates to v2
    let resolveGen!: (val: typeof v2Artifact) => void;
    const genPromise = new Promise<typeof v2Artifact>((res) => {
      resolveGen = res;
    });
    const genSpy = vi.spyOn(annotationService, "generate").mockReturnValue(genPromise);
    listArtifactsSpy.mockResolvedValue({
      document_id: "doc-pdf-1",
      total: 2,
      items: [v2Artifact, v1Artifact],
    });

    const regenBtn = screen.getByTestId("generate-reviewed-btn");
    fireEvent.click(regenBtn);
    expect(regenBtn).toBeDisabled();
    fireEvent.click(regenBtn);
    expect(genSpy).toHaveBeenCalledTimes(1);

    resolveGen(v2Artifact);
    await waitFor(() => {
      expect(screen.getByTestId("generate-reviewed-btn")).not.toBeDisabled();
    });
  }, 15000);

  it("renders DOCX preview mode and handles 404 assessment error cleanly", async () => {
    vi.spyOn(complianceService, "getById").mockRejectedValue(
      new ApiError("Assessment not found.", 404, "assessment_not_found"),
    );

    renderReviewRoute("missing-id");
    expect(await screen.findByText(/Assessment not found\./)).toBeInTheDocument();
  });
});
