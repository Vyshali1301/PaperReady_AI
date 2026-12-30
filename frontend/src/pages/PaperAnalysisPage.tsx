import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Play } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { CapabilityBadge } from "../components/common/CapabilityBadge";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { StatusBadge } from "../components/common/StatusBadge";
import { FindingsList } from "../components/analysis/FindingsList";
import { ReferenceVerificationPanel } from "../components/analysis/ReferenceVerificationPanel";
import { useAsync } from "../hooks/useAsync";
import { analysisService } from "../services/analysisService";
import { ApiError } from "../services/apiClient";
import { documentService } from "../services/documentService";
import type { DocumentAnalysisResponse, FindingSchema } from "../types/analysis";

type ModuleTab =
  | "document"
  | "structure"
  | "figures"
  | "citations"
  | "writing"
  | "images";

export function PaperAnalysisPage() {
  const { documentId = "" } = useParams<{ documentId: string }>();

  const doc = useAsync((signal) => documentService.getById(documentId, signal), [documentId]);
  const content = useAsync(
    (signal) => documentService.getContent(documentId, signal),
    [documentId],
  );

  const [analysis, setAnalysis] = useState<DocumentAnalysisResponse | null>(null);
  const [analysisStatus, setAnalysisStatus] = useState<string | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(true);
  const [analysisError, setAnalysisError] = useState<unknown>(null);
  const [triggering, setTriggering] = useState(false);
  const [verifyExternal, setVerifyExternal] = useState(false);
  const [activeTab, setActiveTab] = useState<ModuleTab>("document");

  const reconcileAnalysis = useCallback(
    async (signal?: AbortSignal) => {
      setAnalysisLoading(true);
      setAnalysisError(null);
      try {
        const statusRes = await analysisService.getStatus(documentId, signal);
        setAnalysisStatus(statusRes.status);
        if (statusRes.status === "COMPLETED") {
          const full = await analysisService.getFull(documentId, signal);
          setAnalysis(full);
        } else if (statusRes.status === "FAILED") {
          setAnalysis(null);
          setAnalysisError(
            new Error(statusRes.error_message || "Document analysis failed."),
          );
        }
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setAnalysisStatus(null);
          setAnalysis(null);
        } else if (!signal?.aborted) {
          setAnalysisError(err);
        }
      } finally {
        if (!signal?.aborted) {
          setAnalysisLoading(false);
        }
      }
    },
    [documentId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void reconcileAnalysis(controller.signal);
    return () => controller.abort();
  }, [reconcileAnalysis]);

  // Poll while backend reports PROCESSING
  useEffect(() => {
    if (analysisStatus !== "PROCESSING") return;
    const timer = window.setInterval(() => {
      void reconcileAnalysis();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [analysisStatus, reconcileAnalysis]);

  const handleRunAnalysis = async () => {
    setTriggering(true);
    setAnalysisError(null);
    try {
      const full = await analysisService.trigger(documentId, {
        verify_external_references: verifyExternal,
      });
      setAnalysis(full);
      setAnalysisStatus(full.status);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setAnalysisStatus("PROCESSING");
        void reconcileAnalysis();
      } else {
        setAnalysisError(err);
        void reconcileAnalysis();
      }
    } finally {
      setTriggering(false);
    }
  };

  const filterFindings = (modules: string[]): FindingSchema[] =>
    (analysis?.findings ?? []).filter((f) => modules.includes(f.module_name));

  const isRunning = triggering || analysisStatus === "PROCESSING";
  const canAnalyze = doc.data?.processing_status === "EXTRACTED";

  const tabs: Array<{ id: ModuleTab; label: string }> = [
    { id: "document", label: "Document & Formatting" },
    { id: "structure", label: "Structure & Sections" },
    { id: "figures", label: "Figures & Cross-Refs" },
    { id: "citations", label: "Citations & References" },
    { id: "writing", label: "AI-Writing Risk" },
    { id: "images", label: "Figure & Image Analysis" },
  ];

  return (
    <div className="space-y-6">
      <div className="no-print">
        <Link
          to="/papers"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#526275] hover:text-[#293B50]"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to My Papers
        </Link>
      </div>

      <PageHeader
        title={doc.data?.original_filename ?? "Manuscript Inspection"}
        subtitle={
          doc.data
            ? `Document ID: ${doc.data.id} · Status: ${doc.data.processing_status}`
            : "Loading manuscript metadata..."
        }
        actions={
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-1.5 text-xs text-[#526275]">
              <input
                type="checkbox"
                checked={verifyExternal}
                disabled={isRunning || !canAnalyze}
                onChange={(e) => setVerifyExternal(e.target.checked)}
                className="rounded border-[#C8BFB2]"
              />
              Verify references via Crossref
            </label>
            <button
              type="button"
              disabled={isRunning || !canAnalyze}
              onClick={handleRunAnalysis}
              className="inline-flex items-center gap-1.5 rounded bg-[#293B50] px-3.5 py-1.5 text-sm font-medium text-white hover:bg-[#1E2C3C] disabled:opacity-50"
            >
              <Play className="h-4 w-4" aria-hidden="true" />
              {isRunning
                ? "Analyzing..."
                : analysis
                  ? "Re-run Analysis"
                  : "Run Phase 3 Analysis"}
            </button>
            {analysis?.status === "COMPLETED" ? (
              <Link
                to={`/assessments/new?documentId=${documentId}`}
                className="rounded border border-[#BFD0E8] bg-[#DCE5F2] px-3 py-1.5 text-sm font-medium text-[#233B59] hover:bg-[#CBD8EC]"
              >
                Evaluate Against Conference
              </Link>
            ) : null}
          </div>
        }
      />

      {doc.error ? <ErrorAlert error={doc.error} onRetry={doc.refresh} /> : null}
      {analysisError ? <ErrorAlert error={analysisError} title="Analysis Error" /> : null}

      {analysisStatus === "PROCESSING" ? (
        <LoadingState message="Paper analysis is currently processing on the server. Polling status..." />
      ) : null}

      {/* Module Tabs */}
      <div role="tablist" aria-label="Analysis Modules" className="flex flex-wrap gap-2 border-b border-[#E4DDD3] pb-2">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`rounded px-3 py-1.5 text-xs font-medium transition-colors ${
              activeTab === tab.id
                ? "bg-[#293B50] text-white"
                : "bg-[#FCFBF8] text-[#526275] hover:bg-[#EAE4DA]"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {activeTab === "document" ? (
        <section className="space-y-4">
          <div className="flex items-center justify-between rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
            <div>
              <h2 className="font-serif text-base font-semibold text-[#293B50]">
                Module 1: Document &amp; Formatting Analysis
              </h2>
              <p className="mt-1 text-xs text-[#526275]">
                DOCX metadata and text extraction are active. Exact page counts, margins, font
                sizes, and line spacing are not yet implemented.
              </p>
            </div>
            <CapabilityBadge level="Partially Available" />
          </div>

          {content.loading ? (
            <LoadingState message="Loading extracted document content..." />
          ) : content.error ? (
            <ErrorAlert error={content.error} onRetry={content.refresh} />
          ) : content.data ? (
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
                <h3 className="text-sm font-semibold text-[#293B50]">DOCX Core Metadata</h3>
                <dl className="mt-2 space-y-1 text-xs">
                  {Object.entries(content.data.document_metadata ?? {}).map(([k, v]) => (
                    <div key={k} className="flex justify-between gap-4 border-b border-[#F5F1EB] py-1">
                      <dt className="font-mono text-[#526275]">{k}</dt>
                      <dd className="text-right text-[#293B50]">{String(v ?? "—")}</dd>
                    </div>
                  ))}
                </dl>
              </div>
              <div className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
                <h3 className="text-sm font-semibold text-[#293B50]">Extraction Summary</h3>
                <pre className="mt-2 max-h-64 overflow-auto rounded bg-[#F5F1EB] p-3 font-mono text-xs text-[#293B50]">
                  {JSON.stringify(
                    {
                      processing_status: content.data.processing_status,
                      extraction_status: content.data.extraction_status,
                      counts:
                        (content.data.extracted_content?.counts as Record<string, unknown>) ?? null,
                      warnings:
                        (content.data.extracted_content?.warnings as unknown[]) ?? [],
                    },
                    null,
                    2,
                  )}
                </pre>
              </div>
            </div>
          ) : null}
        </section>
      ) : analysisLoading ? (
        <LoadingState message="Loading analysis results..." />
      ) : !analysis ? (
        <EmptyState
          title="Analysis Not Yet Run"
          description="Trigger Phase 3 analysis to inspect structure, cross-references, citations, and writing-risk indicators."
          action={
            canAnalyze ? (
              <button
                type="button"
                disabled={isRunning}
                onClick={handleRunAnalysis}
                className="rounded bg-[#293B50] px-4 py-2 text-xs font-medium text-white"
              >
                Run Phase 3 Analysis
              </button>
            ) : undefined
          }
        />
      ) : activeTab === "structure" ? (
        <section className="space-y-4">
          <div className="flex items-center justify-between rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
            <div>
              <h2 className="font-serif text-base font-semibold text-[#293B50]">
                Module 4: Paper Structure &amp; Section Analysis
              </h2>
              <p className="mt-1 text-xs text-[#526275]">
                Analysis version: <span className="font-mono">{analysis.analysis_version}</span>
              </p>
            </div>
            <CapabilityBadge level="Available" />
          </div>
          <FindingsList findings={filterFindings(["structure", "section_content"])} />
        </section>
      ) : activeTab === "figures" ? (
        <section className="space-y-4">
          <div className="flex items-center justify-between rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
            <div>
              <h2 className="font-serif text-base font-semibold text-[#293B50]">
                Module 2: Figure &amp; Table Cross-Reference Analysis
              </h2>
              <p className="mt-1 text-xs text-[#526275]">
                Extracts embedded tables, captions, and verifies in-text callout targets.
              </p>
            </div>
            <CapabilityBadge level="Available" />
          </div>
          <FindingsList findings={filterFindings(["figures_tables", "cross_references"])} />
        </section>
      ) : activeTab === "citations" ? (
        <section className="space-y-4">
          <div className="flex items-center justify-between rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
            <div>
              <h2 className="font-serif text-base font-semibold text-[#293B50]">
                Module 3: Citation &amp; Reference Verification
              </h2>
              <p className="mt-1 text-xs text-[#526275]">
                Matches in-text citations to reference entries and checks bibliography completeness.
              </p>
            </div>
            <CapabilityBadge level="Available" />
          </div>
          <FindingsList findings={filterFindings(["citations"])} />
          <ReferenceVerificationPanel
            documentId={documentId}
            initialTotalReferences={Number((analysis.references_result as Record<string, unknown> | null)?.total_references ?? 0)}
          />
        </section>
      ) : activeTab === "writing" ? (
        <section className="space-y-4">
          <div className="flex items-center justify-between rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
            <div>
              <h2 className="font-serif text-base font-semibold text-[#293B50]">
                Module 5: AI-Writing Risk Analysis
              </h2>
              <p className="mt-1 text-xs text-[#526275]">
                Heuristic linguistic indicators only. Does not establish or claim definitive AI
                authorship detection.
              </p>
            </div>
            <CapabilityBadge level="Available" />
          </div>
          <FindingsList findings={filterFindings(["ai_writing"])} />
        </section>
      ) : (
        <section className="space-y-4">
          <div className="flex items-center justify-between rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
            <div>
              <h2 className="font-serif text-base font-semibold text-[#293B50]">
                Module 6: Figure &amp; Image Intelligence
              </h2>
              <p className="mt-1 text-xs text-[#526275]">
                DPI, resolution, legibility, and visual content inspection are planned for a future
                phase and are not yet implemented.
              </p>
            </div>
            <CapabilityBadge level="Not Yet Supported" />
          </div>
          <div className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4 text-xs text-[#526275]">
            <p className="font-semibold text-[#293B50]">Basic Embedded Image Metadata (Phase 3):</p>
            <pre className="mt-2 max-h-56 overflow-auto rounded bg-[#F5F1EB] p-3 font-mono text-[#293B50]">
              {JSON.stringify(analysis.figures_tables_result?.figures ?? [], null, 2)}
            </pre>
            <div className="mt-3 flex items-center gap-2">
              <StatusBadge status="UNKNOWN" />
              <span>Visual image quality and legibility remain unverified.</span>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
