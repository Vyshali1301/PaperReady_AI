import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FindingsReviewPanel, buildUnifiedReviewFindings } from "./FindingsReviewPanel";
import type { FindingAnnotationResponse } from "../../types/annotation";
import type { FindingSchema } from "../../types/analysis";

function makeAnnotation(
  id: string,
  excerpt: string
): FindingAnnotationResponse {
  return {
    id,
    document_id: "doc-1",
    artifact_id: "art-1",
    anchor_id: `anc-${id}`,
    finding_id: "xref-unreferenced-figures",
    analysis_module: "cross_references",
    annotation_type: "comment",
    annotation_status: "APPLIED",
    exact_excerpt: excerpt,
    comment_text: `Unreferenced figure(s): 1.1, 1.2, 1.3, 1.4, 1.5.`,
    highlight_color: "yellow",
    page_number: null,
    bbox: null,
    severity: "medium",
    match_method: "EXACT",
    confidence: 1.0,
    reason: null,
    created_at: "2026-12-29T00:00:00Z",
  };
}

describe("FindingsReviewPanel grouping and report-only status preservation", () => {
  it("collapses multiple annotation targets for one logical finding into a single grouped card without duplicate suggestions", () => {
    const annotations: FindingAnnotationResponse[] = [
      makeAnnotation("ann-1", "Figure 1.1: Client Requirement Processing"),
      makeAnnotation("ann-2", "Figure 1.2: Developer Skill Matching"),
      makeAnnotation("ann-3", "Figure 1.3: Team Formation"),
      makeAnnotation("ann-4", "Figure 1.4: Credibility Prediction"),
      makeAnnotation("ann-5", "Figure 1.5: Precision-Recall Curve"),
    ];

    const phase3Findings: FindingSchema[] = [
      {
        module_name: "cross_references",
        finding_id: "xref-unreferenced-figures",
        status: "WARNING",
        severity: "medium",
        short_description: "Unreferenced figure(s): 1.1, 1.2, 1.3, 1.4, 1.5.",
        detailed_explanation: "Extracted figure caption(s) were never cited in the body text.",
        evidence: [
          "Figure 1.1: Client Requirement Processing",
          "Figure 1.2: Developer Skill Matching",
        ],
        location: "Manuscript captions",
        confidence: "high",
        limitations: null,
        suggested_action: "Reference every figure explicitly in the manuscript text.",
      },
    ];

    const grouped = buildUnifiedReviewFindings(annotations, [], phase3Findings, []);

    expect(grouped).toHaveLength(1);
    expect(grouped[0].finding_id).toBe("xref-unreferenced-figures");
    expect(grouped[0].finding_status).toBe("WARNING");
    expect(grouped[0].target_locations).toHaveLength(5);
  });

  it("preserves PASS, WARNING, and ISSUE statuses on report-only and applied findings", () => {
    const annotations: FindingAnnotationResponse[] = [
      {
        ...makeAnnotation("ann-issue", "[1] Incomplete"),
        finding_id: "ref-broken",
        analysis_module: "citations_references",
        severity: "high",
      },
      {
        ...makeAnnotation("ann-pass", ""),
        finding_id: "doc_fmt_baseline",
        analysis_module: "document_formatting",
        annotation_status: "SKIPPED_UNANCHORED",
        severity: "low",
        exact_excerpt: null,
        reason: "Document-level formatting check.",
      },
    ];

    const phase3Findings: FindingSchema[] = [
      {
        module_name: "citations_references",
        finding_id: "ref-broken",
        status: "ISSUE",
        severity: "high",
        short_description: "Incomplete reference entry",
        detailed_explanation: "Reference [1] is missing publication year.",
        evidence: ["[1] Incomplete"],
        location: "References",
        confidence: "high",
        limitations: null,
        suggested_action: "Add publication year.",
      },
      {
        module_name: "document_formatting",
        finding_id: "doc_fmt_baseline",
        status: "PASS",
        severity: "low",
        short_description: "Formatting baseline",
        detailed_explanation: "Font size matches IEEE baseline.",
        evidence: [],
        location: "Document-level",
        confidence: "high",
        limitations: null,
        suggested_action: null,
      },
    ];

    const grouped = buildUnifiedReviewFindings(annotations, [], phase3Findings, []);
    const statuses = grouped.map((g) => g.finding_status);
    expect(statuses).toContain("ISSUE");
    expect(statuses).toContain("PASS");
  });

  it("renders clickable target navigation pills for grouped multi-target findings", () => {
    const annotations: FindingAnnotationResponse[] = [
      makeAnnotation("ann-1", "Figure 1.1: Client Requirement Processing"),
      makeAnnotation("ann-2", "Figure 1.2: Developer Skill Matching"),
    ];
    const grouped = buildUnifiedReviewFindings(annotations, [], [], []);
    const onSelectFinding = vi.fn();

    render(
      <FindingsReviewPanel
        findings={grouped}
        selectedFindingId="xref-unreferenced-figures"
        onSelectFinding={onSelectFinding}
        moduleFilter=""
        onModuleFilterChange={vi.fn()}
        severityFilter=""
        onSeverityFilterChange={vi.fn()}
        statusFilter="all"
        onStatusFilterChange={vi.fn()}
      />
    );

    const targetBtns = screen.getAllByRole("button", { name: /^Target \d+$/ });
    expect(targetBtns).toHaveLength(2);
    fireEvent.click(targetBtns[1]);
    expect(onSelectFinding).toHaveBeenCalledWith(
      expect.objectContaining({
        exact_excerpt: "Figure 1.2: Developer Skill Matching",
      })
    );
  });

  it("displays clear no-correction message for PASS report-only findings", () => {
    const annotations: FindingAnnotationResponse[] = [
      {
        ...makeAnnotation("ann-pass", ""),
        finding_id: "struct-core-sections-present",
        analysis_module: "structure",
        annotation_status: "SKIPPED_UNANCHORED",
        severity: "info",
        exact_excerpt: null,
        reason: null,
      },
    ];
    const phase3Findings: FindingSchema[] = [
      {
        module_name: "structure",
        finding_id: "struct-core-sections-present",
        status: "PASS",
        severity: "info",
        short_description: "Core sections detected",
        detailed_explanation: "Abstract and Introduction detected.",
        evidence: [],
        location: "Document",
        confidence: "high",
        limitations: null,
        suggested_action: null,
      },
    ];
    const grouped = buildUnifiedReviewFindings(annotations, [], phase3Findings, []);
    render(
      <FindingsReviewPanel
        findings={grouped}
        selectedFindingId={null}
        onSelectFinding={vi.fn()}
        moduleFilter=""
        onModuleFilterChange={vi.fn()}
        severityFilter=""
        onSeverityFilterChange={vi.fn()}
        statusFilter="all"
        onStatusFilterChange={vi.fn()}
      />
    );
    expect(
      screen.getByText("Detected successfully. No corrective text annotation is necessary.")
    ).toBeInTheDocument();
  });
});
