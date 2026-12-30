import { useEffect, useState } from "react";
import { ArrowLeft, Download, FileCheck2, RefreshCw } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { DocxManuscriptPreview } from "../components/review/DocxManuscriptPreview";
import {
  FindingsReviewPanel,
  buildUnifiedReviewFindings,
  type UnifiedReviewFinding,
} from "../components/review/FindingsReviewPanel";
import { PdfPageViewer } from "../components/review/PdfPageViewer";
import { useAsync } from "../hooks/useAsync";
import { analysisService } from "../services/analysisService";
import { annotationService } from "../services/annotationService";
import { complianceService } from "../services/complianceService";
import { documentService } from "../services/documentService";
import type {
  ArtifactSummaryResponse,
  FindingAnnotationResponse,
  GeneratedArtifactResponse,
} from "../types/annotation";

export function AssessmentReviewPage() {
  const { assessmentId = "" } = useParams<{ assessmentId: string }>();

  const assessment = useAsync(
    (signal) => complianceService.getById(assessmentId, signal),
    [assessmentId],
  );
  const documentId = assessment.data?.document_id ?? "";
  const analysisId = assessment.data?.document_analysis_id ?? undefined;

  const doc = useAsync(
    (signal) =>
      documentId ? documentService.getById(documentId, signal) : Promise.resolve(null),
    [documentId],
    Boolean(documentId),
  );

  const isPdf = doc.data?.file_extension?.toLowerCase() === ".pdf";
  const isDocx = doc.data?.file_extension?.toLowerCase() === ".docx";

  const pagesRes = useAsync(
    (signal) =>
      documentId && isPdf ? documentService.getPages(documentId, signal) : Promise.resolve(null),
    [documentId, isPdf],
    Boolean(documentId && isPdf),
  );

  const contentRes = useAsync(
    (signal) =>
      documentId && isDocx ? documentService.getContent(documentId, signal) : Promise.resolve(null),
    [documentId, isDocx],
    Boolean(documentId && isDocx),
  );

  const analysisRes = useAsync(
    (signal) =>
      documentId ? analysisService.getFull(documentId, signal) : Promise.resolve(null),
    [documentId],
    Boolean(documentId),
  );

  const anchorsRes = useAsync(
    (signal) =>
      documentId
        ? annotationService.listAnchors(documentId, analysisId, signal)
        : Promise.resolve(null),
    [documentId, analysisId],
    Boolean(documentId),
  );

  const artifactsRes = useAsync(
    (signal) =>
      documentId ? annotationService.listArtifacts(documentId, undefined, signal) : Promise.resolve(null),
    [documentId],
    Boolean(documentId),
  );

  const [selectedArtifactId, setSelectedArtifactId] = useState<string>("");
  const [artifactAnnotations, setArtifactAnnotations] = useState<FindingAnnotationResponse[]>([]);
  const [artifactSummary, setArtifactSummary] = useState<ArtifactSummaryResponse | null>(null);
  const [artifactLoadError, setArtifactLoadError] = useState<unknown>(null);

  const [generating, setGenerating] = useState(false);
  const [genError, setGenError] = useState<unknown>(null);

  const [currentPage, setCurrentPage] = useState(1);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [moduleFilter, setModuleFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "applied" | "skipped">("all");

  const artifacts = artifactsRes.data?.items ?? [];
  const activeArtifact: GeneratedArtifactResponse | null =
    artifacts.find((a) => a.id === selectedArtifactId) ??
    artifacts.find((a) => a.status === "COMPLETED") ??
    artifacts[0] ??
    null;

  useEffect(() => {
    if (!documentId || !activeArtifact) {
      setArtifactAnnotations([]);
      setArtifactSummary(null);
      return;
    }
    const ac = new AbortController();
    setArtifactLoadError(null);
    Promise.all([
      annotationService.listArtifactAnnotations(documentId, activeArtifact.id, undefined, ac.signal),
      annotationService.getArtifactSummary(documentId, activeArtifact.id, ac.signal),
    ])
      .then(([annList, summary]) => {
        setArtifactAnnotations(annList.items);
        setArtifactSummary(summary);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setArtifactLoadError(err);
      });
    return () => ac.abort();
  }, [documentId, activeArtifact?.id]);

  const handleGenerate = async (forceRegenerate: boolean) => {
    if (!documentId || generating) return;
    setGenerating(true);
    setGenError(null);
    try {
      const created = await annotationService.generate(documentId, {
        analysis_id: analysisId ?? null,
        assessment_id: assessment.data?.id ?? null,
        force_regenerate: forceRegenerate,
      });
      setSelectedArtifactId(created.id);
      artifactsRes.refresh();
    } catch (err) {
      setGenError(err);
    } finally {
      setGenerating(false);
    }
  };

  const unifiedFindings = buildUnifiedReviewFindings(
    artifactAnnotations,
    anchorsRes.data?.items ?? [],
    analysisRes.data?.findings ?? [],
    assessment.data?.findings ?? [],
  );
  const selectedFinding =
    unifiedFindings.find((f) => f.finding_id === selectedFindingId) ?? null;

  const handleSelectFinding = (item: UnifiedReviewFinding) => {
    setSelectedFindingId(item.finding_id);
    if (isPdf && item.page_number) {
      setCurrentPage(item.page_number);
    }
  };

  const handleSelectPdfOverlay = (ann: FindingAnnotationResponse) => {
    setSelectedFindingId(ann.finding_id);
  };

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-center justify-between gap-2">
        <Link
          to={`/assessments/${assessmentId}`}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#526275] hover:text-[#293B50]"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to Assessment Results
        </Link>
        <Link
          to={`/assessments/${assessmentId}/report`}
          className="text-xs font-medium text-[#293B50] underline hover:text-[#1E2C3C]"
        >
          View Compliance Report
        </Link>
      </div>

      <PageHeader
        title="Manuscript Reviewer"
        subtitle={
          doc.data
            ? `Original: ${doc.data.original_filename} · Assessment: ${assessmentId.slice(0, 8)}`
            : "Loading manuscript review workspace..."
        }
        actions={
          documentId ? (
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={generating}
                onClick={() => handleGenerate(Boolean(activeArtifact?.status === "COMPLETED"))}
                data-testid="generate-reviewed-btn"
                className="inline-flex items-center gap-1.5 rounded bg-[#293B50] px-3.5 py-1.5 text-sm font-medium text-white hover:bg-[#1E2C3C] disabled:opacity-50"
              >
                <RefreshCw
                  className={`h-4 w-4 ${generating ? "animate-spin" : ""}`}
                  aria-hidden="true"
                />
                {generating
                  ? "Generating Reviewed File..."
                  : activeArtifact?.status === "COMPLETED"
                    ? "Regenerate Reviewed Copy"
                    : "Generate Reviewed Copy"}
              </button>

              {activeArtifact?.status === "COMPLETED" ? (
                <a
                  href={annotationService.getArtifactDownloadUrl(documentId, activeArtifact.id)}
                  download={activeArtifact.download_filename}
                  data-testid="download-reviewed-link"
                  className="inline-flex items-center gap-1.5 rounded border border-[#1E4D3B] bg-[#E6F0EC] px-3.5 py-1.5 text-sm font-medium text-[#1E4D3B] hover:bg-[#D4E6DF]"
                >
                  <Download className="h-4 w-4" aria-hidden="true" />
                  Download {activeArtifact.download_filename}
                </a>
              ) : null}
            </div>
          ) : null
        }
      />

      {assessment.loading ? <LoadingState message="Loading assessment context..." /> : null}
      {assessment.error ? (
        <ErrorAlert error={assessment.error} onRetry={assessment.refresh} />
      ) : null}
      {genError ? <ErrorAlert error={genError} /> : null}
      {artifactLoadError ? <ErrorAlert error={artifactLoadError} /> : null}

      {/* Artifact version & summary bar */}
      {artifacts.length > 0 && activeArtifact ? (
        <section
          aria-label="Reviewed artifact summary"
          className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs">
              <FileCheck2 className="h-4 w-4 text-[#1E4D3B]" aria-hidden="true" />
              <span className="font-semibold text-[#293B50]">
                Reviewed Artifact ({activeArtifact.artifact_type})
              </span>
              <span className="rounded border border-[#D6CEC2] bg-[#F5F1EB] px-2 py-0.5 font-mono text-[11px]">
                {activeArtifact.status}
              </span>
              {activeArtifact.error_message ? (
                <span className="text-[#991B1B]">{activeArtifact.error_message}</span>
              ) : null}
            </div>

            <div className="flex items-center gap-2 text-xs">
              <label htmlFor="artifact-version-select" className="text-[#526275]">
                Version:
              </label>
              <select
                id="artifact-version-select"
                value={activeArtifact.id}
                onChange={(e) => setSelectedArtifactId(e.target.value)}
                className="rounded border border-[#D6CEC2] bg-white px-2 py-1 font-mono text-xs text-[#293B50]"
              >
                {artifacts.map((art) => (
                  <option key={art.id} value={art.id}>
                    v{art.version_number} ({art.status})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {artifactSummary ? (
            <div className="mt-3 grid grid-cols-2 gap-3 border-t border-[#E4DDD3] pt-3 text-xs sm:grid-cols-4">
              <div>
                <span className="text-[#526275]">Eligible Findings:</span>{" "}
                <strong className="text-[#293B50]">
                  {artifactSummary.total_eligible_findings}
                </strong>
              </div>
              <div>
                <span className="text-[#526275]">Applied:</span>{" "}
                <strong className="text-[#1E4D3B]">{artifactSummary.applied_count}</strong>
              </div>
              <div>
                <span className="text-[#526275]">Skipped:</span>{" "}
                <strong className="text-[#92400E]">{artifactSummary.skipped_count}</strong>
              </div>
              <div>
                <span className="text-[#526275]">Unsupported:</span>{" "}
                <strong className="text-[#4B325E]">
                  {artifactSummary.unsupported_locations_count}
                </strong>
              </div>
            </div>
          ) : null}
        </section>
      ) : null}

      {/* Main two-column workspace */}
      {doc.data ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-7">
            {isPdf ? (
              <PdfPageViewer
                fileUrl={documentService.getFileUrl(documentId)}
                pages={pagesRes.data?.pages ?? []}
                pageCount={pagesRes.data?.page_count ?? 1}
                currentPage={currentPage}
                onPageChange={setCurrentPage}
                annotations={artifactAnnotations}
                selectedFindingId={selectedFindingId}
                onSelectAnnotation={handleSelectPdfOverlay}
              />
            ) : isDocx ? (
              <DocxManuscriptPreview
                content={contentRes.data}
                highlightedParagraphIndex={selectedFinding?.paragraph_index ?? null}
                highlightedExcerpt={selectedFinding?.exact_excerpt ?? null}
              />
            ) : (
              <EmptyState
                title="Preview unavailable"
                description={`Manuscript format '${doc.data.file_extension}' does not support interactive preview.`}
              />
            )}
          </div>

          <div className="lg:col-span-5">
            <FindingsReviewPanel
              findings={unifiedFindings}
              selectedFindingId={selectedFindingId}
              onSelectFinding={handleSelectFinding}
              moduleFilter={moduleFilter}
              onModuleFilterChange={setModuleFilter}
              severityFilter={severityFilter}
              onSeverityFilterChange={setSeverityFilter}
              statusFilter={statusFilter}
              onStatusFilterChange={setStatusFilter}
            />
          </div>
        </div>
      ) : null}
    </div>
  );
}
