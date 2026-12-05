import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";

vi.mock("./services/systemService", () => ({
  systemService: {
    getSystemStatus: vi.fn().mockResolvedValue({
      application: "PaperReady AI",
      version: "0.1.0-phase1",
      phase: "Phase 1: Project Foundation & Architecture",
      database_engine: "postgresql",
      database_connected: false,
      database_status: "not_connected (OperationalError)",
      modules: [
        {
          id: "document_formatting",
          name: "Document and Formatting Analysis",
          package: "app.modules.document / app.modules.formatting",
          status: "planned",
          description: "DOCX parsing, margins, fonts, spacing, page count, and anonymization checks.",
        },
      ],
    }),
  },
}));

describe("App", () => {
  it("renders PaperReady AI header and Phase 1 notice", async () => {
    render(<App />);
    expect(screen.getByText("PaperReady AI")).toBeInTheDocument();
    expect(
      screen.getByText(/Phase 1: Project Foundation & Architecture/i)
    ).toBeInTheDocument();
    expect(await screen.findByText(/Connected \(0\.1\.0-phase1\)/i)).toBeInTheDocument();
  });
});
