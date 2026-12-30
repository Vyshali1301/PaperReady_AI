import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ConferenceReviewWorkflowPage } from "./ConferenceReviewWorkflowPage";
import { conferenceService } from "../services/conferenceService";

vi.mock("../services/conferenceService", () => ({
  conferenceService: {
    analyzeUrl: vi.fn(),
    submitManualGuidelines: vi.fn(),
    confirmRequirements: vi.fn(),
  },
}));

describe("ConferenceReviewWorkflowPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("runs conference-first URL extraction, displays IEEE provisional notice, and confirms requirements", async () => {
    vi.mocked(conferenceService.analyzeUrl).mockResolvedValueOnce({
      conference: {
        id: "conf-1",
        name: "XYZ Conference",
        acronym: null,
        official_url: "https://xyz-conference.org",
        description: null,
        created_at: "2026-12-28T00:00:00Z",
        updated_at: "2026-12-28T00:00:00Z",
        editions: [],
      },
      edition: {
        id: "ed-1",
        conference_id: "conf-1",
        year: 2026,
        edition_label: "2026",
        official_url: "https://xyz-conference.org",
        location: null,
        created_at: "2026-12-28T00:00:00Z",
        updated_at: "2026-12-28T00:00:00Z",
      },
      extraction_run: {
        id: "run-1",
        edition_id: "ed-1",
        run_number: 1,
        status: "FAILED",
        is_refresh: true,
        pages_attempted: 1,
        pages_succeeded: 0,
        reference_timestamp: "2026-12-28T00:00:00Z",
        timezone_assumptions: {},
        changes_summary: null,
        limitations: ["Connection timed out"],
        error_message: "No official conference pages could be retrieved successfully.",
        started_at: "2026-12-28T00:00:00Z",
        completed_at: "2026-12-28T00:00:01Z",
        created_at: "2026-12-28T00:00:00Z",
        updated_at: "2026-12-28T00:00:01Z",
      },
      summary: {
        conference: { id: "conf-1", name: "XYZ Conference" },
        edition: { id: "ed-1", official_url: "https://xyz-conference.org" },
        formatting_standard: {
          standard_code: "IEEE",
          standard_label: "IEEE (Provisional Default)",
          selection_mode: "IEEE_PROVISIONAL",
          reason_message:
            "Conference formatting requirements could not be verified. IEEE formatting is being used provisionally as the default baseline.",
          is_provisional: true,
          has_official_template: false,
          baseline_specs: {},
        },
        latest_extraction: null,
        important_dates: [],
        formatting_rules: [],
        submission_instructions: [],
        expired_items: [],
        uncertain_or_conflicting: [],
        sources: [],
      },
      website_accessible: false,
      access_error: "No official conference pages could be retrieved successfully.",
    });

    vi.mocked(conferenceService.confirmRequirements).mockResolvedValueOnce({
      id: "ed-1",
      conference_id: "conf-1",
      year: 2026,
      edition_label: "2026",
      official_url: "https://xyz-conference.org",
      location: null,
      requirements_confirmed_at: "2026-12-28T00:01:00Z",
      created_at: "2026-12-28T00:00:00Z",
      updated_at: "2026-12-28T00:01:00Z",
    });

    render(
      <MemoryRouter>
        <ConferenceReviewWorkflowPage />
      </MemoryRouter>,
    );

    const urlInput = screen.getByLabelText(/Official Conference Website/i);
    fireEvent.change(urlInput, { target: { value: "https://xyz-conference.org" } });
    fireEvent.click(screen.getByRole("button", { name: /Analyze Conference Requirements/i }));

    await waitFor(() => {
      expect(screen.getByText(/IEEE \(Provisional Default\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Conference website could not be accessed automatically/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Confirm Conference Requirements/i }));

    await waitFor(() => {
      expect(screen.getByText(/Step 3 — Upload Your Research Manuscript/i)).toBeInTheDocument();
    });
  });
});
