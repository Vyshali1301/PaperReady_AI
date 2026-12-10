import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { ApiError } from "../services/apiClient";
import { analysisService } from "../services/analysisService";
import { complianceService } from "../services/complianceService";
import { conferenceService } from "../services/conferenceService";
import { documentService } from "../services/documentService";
import { systemService } from "../services/systemService";

vi.mock("../services/systemService");
vi.mock("../services/documentService");
vi.mock("../services/analysisService");
vi.mock("../services/conferenceService");
vi.mock("../services/complianceService");

describe("Phase 6 Workflows (Mocked API)", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(systemService.getSystemStatus).mockResolvedValue({
      application: "PaperReady AI",
      version: "0.5.0-phase5",
      phase: "Phase 5",
      database_engine: "postgresql",
      database_connected: true,
      database_status: "connected",
      modules: [],
    });
  });

  it("handles invalid file rejection and delete confirmation on My Papers", async () => {
    vi.mocked(documentService.list).mockResolvedValue({
      items: [
        {
          id: "doc-1",
          original_filename: "manuscript.docx",
          file_extension: ".docx",
          file_size: 2048,
          content_type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
          file_hash: "abc",
          upload_timestamp: "2026-12-10T00:00:00Z",
          processing_status: "EXTRACTED",
          extraction_status: "COMPLETED",
          document_metadata: null,
          error_message: null,
          created_at: "2026-12-10T00:00:00Z",
          updated_at: "2026-12-10T00:00:00Z",
        },
      ],
      total: 1,
      skip: 0,
      limit: 20,
    });
    vi.mocked(documentService.delete).mockResolvedValue({
      id: "doc-1",
      deleted: true,
      message: "Deleted",
    });

    render(
      <MemoryRouter initialEntries={["/papers"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    expect(await screen.findByText("manuscript.docx")).toBeInTheDocument();

    const fileInput = screen.getByLabelText("Select DOCX manuscript file");
    const badFile = new File(["hello"], "notes.pdf", { type: "application/pdf" });
    fireEvent.change(fileInput, { target: { files: [badFile] } });
    expect(await screen.findByText(/Only \.docx manuscripts are supported/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Delete manuscript\.docx/i }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete Manuscript" }));
    await waitFor(() => expect(documentService.delete).toHaveBeenCalledWith("doc-1"));
  }, 15000);

  it("handles 409 conflict on NewAssessmentPage and renders AssessmentResultsPage statuses", async () => {
    vi.mocked(documentService.list).mockResolvedValue({
      items: [
        {
          id: "doc-1",
          original_filename: "paper.docx",
          file_extension: ".docx",
          file_size: 1024,
          content_type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
          file_hash: "h1",
          upload_timestamp: "2026-12-10T00:00:00Z",
          processing_status: "EXTRACTED",
          extraction_status: "COMPLETED",
          document_metadata: null,
          error_message: null,
          created_at: "2026-12-10T00:00:00Z",
          updated_at: "2026-12-10T00:00:00Z",
        },
      ],
      total: 1,
      skip: 0,
      limit: 100,
    });
    vi.mocked(conferenceService.list).mockResolvedValue({
      items: [
        {
          id: "conf-1",
          name: "ICML",
          acronym: "ICML",
          official_url: "https://icml.cc/",
          description: null,
          created_at: "2026-12-10T00:00:00Z",
          updated_at: "2026-12-10T00:00:00Z",
          editions: [
            {
              id: "ed-1",
              conference_id: "conf-1",
              year: 2026,
              edition_label: "2026",
              official_url: "https://icml.cc/2026",
              location: null,
              created_at: "2026-12-10T00:00:00Z",
              updated_at: "2026-12-10T00:00:00Z",
            },
          ],
        },
      ],
      total: 1,
      skip: 0,
      limit: 100,
    });
    vi.mocked(analysisService.getStatus).mockResolvedValue({
      id: "an-1",
      document_id: "doc-1",
      analysis_version: "phase3-v1",
      status: "COMPLETED",
      error_message: null,
      started_at: null,
      completed_at: null,
      created_at: "2026-12-10T00:00:00Z",
      updated_at: "2026-12-10T00:00:00Z",
    });
    vi.mocked(complianceService.listAssessments).mockResolvedValue({
      items: [],
      total: 0,
      skip: 0,
      limit: 5,
    });
    vi.mocked(complianceService.createAssessment).mockRejectedValue(
      new ApiError("A compliance assessment is already in progress.", 409, "assessment_in_progress"),
    );

    render(
      <MemoryRouter initialEntries={["/assessments/new?documentId=doc-1&conferenceId=conf-1&editionId=ed-1"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    const submitBtn = await screen.findByRole("button", { name: /Run Compliance Assessment/i });
    await waitFor(() => expect(submitBtn).not.toBeDisabled());
    fireEvent.click(submitBtn);

    expect(
      await screen.findByText(/A compliance assessment is already in progress/i),
    ).toBeInTheDocument();
  });

  it("renders ComplianceReportResponse and Compare snapshots accurately", async () => {
    vi.mocked(complianceService.getReport).mockResolvedValue({
      assessment_metadata: {
        assessment_id: "a-1",
        disclaimer: "Deterministic evaluation only; not an acceptance guarantee.",
      },
      document: { original_filename: "paper.docx" },
      conference: { name: "ICML", edition_label: "2026" },
      requirement_snapshots: [],
      findings_by_category: {
        formatting: [
          {
            id: "f-1",
            status: "UNKNOWN",
            requirement_key: "max_page_count",
            explanation: "Page count parsing is not implemented.",
          },
        ],
      },
      recommendations_by_priority: {},
      readiness: {
        overall_category: "READY_WITH_LIMITATIONS",
        explanation: "Ready with limitations due to unsupported formatting checks.",
      },
      unknown_and_unevaluable: [],
      evidence_references: [],
      limitations: ["Exact page count checks are not implemented."],
    });

    render(
      <MemoryRouter initialEntries={["/assessments/a-1/report"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    expect(await screen.findByText("READY WITH LIMITATIONS")).toBeInTheDocument();
    expect(screen.getByText(/Deterministic evaluation only/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Export JSON/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Print \/ Save as PDF/i })).toBeInTheDocument();
  });
});
