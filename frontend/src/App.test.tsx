import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";

vi.mock("./services/systemService", () => ({
  systemService: {
    getSystemStatus: vi.fn().mockResolvedValue({
      application: "PaperReady AI",
      version: "0.5.0-phase5",
      phase: "Phase 5: Compliance and Recommendation Engine",
      database_engine: "postgresql",
      database_connected: true,
      database_status: "connected",
      modules: [
        {
          id: "document_formatting",
          name: "Document and Formatting Analysis",
          package: "app.modules.document / app.modules.formatting",
          status: "in_progress",
          description: "DOCX parsing, margins, fonts, spacing, page count, and anonymization checks.",
        },
        {
          id: "image_analysis",
          name: "Figure and Image Intelligence",
          package: "app.modules.image_analysis",
          status: "planned",
          description: "Embedded image DPI, resolution, legibility, and caption alignment.",
        },
        {
          id: "recommendations",
          name: "Publication Readiness and Recommendation Engine",
          package: "app.modules.compliance / app.modules.recommendations",
          status: "implemented",
          description: "Evidence-based compliance comparison and prioritized improvement guidance.",
        },
      ],
    }),
  },
}));

vi.mock("./services/documentService", () => ({
  documentService: {
    list: vi.fn().mockResolvedValue({ items: [], total: 2, skip: 0, limit: 5 }),
  },
}));

vi.mock("./services/conferenceService", () => ({
  conferenceService: {
    list: vi.fn().mockResolvedValue({ items: [], total: 1, skip: 0, limit: 5 }),
  },
}));

vi.mock("./services/complianceService", () => ({
  complianceService: {
    listAssessments: vi.fn().mockResolvedValue({ items: [], total: 3, skip: 0, limit: 5 }),
  },
}));

describe("App", () => {
  it("renders PaperReady AI navigation, live counts, and honest module capability badges", async () => {
    render(<App />);
    expect(screen.getAllByText("PaperReady AI").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: /My Papers/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Conferences/i })).toBeInTheDocument();

    expect(await screen.findByText(/API 0\.5\.0-phase5/i)).toBeInTheDocument();
    expect(await screen.findByText("Partially Available")).toBeInTheDocument();
    expect(await screen.findByText("Not Yet Supported")).toBeInTheDocument();
    expect(await screen.findByText("Available")).toBeInTheDocument();
  });
});
