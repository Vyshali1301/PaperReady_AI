import { useEffect, useState } from "react";
import { ClipboardCheck } from "lucide-react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { useAsync } from "../hooks/useAsync";
import { analysisService } from "../services/analysisService";
import { ApiError } from "../services/apiClient";
import { complianceService } from "../services/complianceService";
import { conferenceService } from "../services/conferenceService";
import { documentService } from "../services/documentService";

export function NewAssessmentPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const docs = useAsync((signal) => documentService.list(0, 100, signal), []);
  const confs = useAsync((signal) => conferenceService.list(0, 100, signal), []);

  const [documentId, setDocumentId] = useState(searchParams.get("documentId") || "");
  const [conferenceId, setConferenceId] = useState(searchParams.get("conferenceId") || "");
  const [editionId, setEditionId] = useState(searchParams.get("editionId") || "");

  const [analysisReady, setAnalysisReady] = useState<boolean | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [pollingActive, setPollingActive] = useState(false);
  const [submitError, setSubmitError] = useState<unknown>(null);

  const selectedConf = confs.data?.items.find((c) => c.id === conferenceId);
  const editions = selectedConf?.editions ?? [];

  useEffect(() => {
    if (selectedConf && editions.length > 0 && !editions.some((e) => e.id === editionId)) {
      setEditionId(editions[0].id);
    }
  }, [selectedConf, editions, editionId]);

  useEffect(() => {
    if (!documentId) {
      setAnalysisReady(null);
      return;
    }
    const controller = new AbortController();
    analysisService
      .getStatus(documentId, controller.signal)
      .then((res) => setAnalysisReady(res.status === "COMPLETED"))
      .catch(() => {
        if (!controller.signal.aborted) setAnalysisReady(false);
      });
    return () => controller.abort();
  }, [documentId]);

  // Reconcile if a PROCESSING assessment already exists for this pair
  useEffect(() => {
    if (!documentId || !editionId) {
      setPollingActive(false);
      return;
    }
    const controller = new AbortController();
    complianceService
      .listAssessments({ documentId, editionId, limit: 5 }, controller.signal)
      .then((res) => {
        const proc = res.items.find((a) => a.status === "PROCESSING");
        setPollingActive(Boolean(proc));
      })
      .catch(() => {
        // Ignore transient check errors
      });
    return () => controller.abort();
  }, [documentId, editionId]);

  useEffect(() => {
    if (!pollingActive || !documentId || !editionId) return;
    const timer = window.setInterval(async () => {
      try {
        const res = await complianceService.listAssessments({ documentId, editionId, limit: 5 });
        const proc = res.items.find((a) => a.status === "PROCESSING");
        if (!proc) {
          setPollingActive(false);
          const latest = res.items[0];
          if (latest && latest.status === "COMPLETED") {
            navigate(`/assessments/${latest.id}`);
          }
        }
      } catch {
        // Keep polling on transient error
      }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [pollingActive, documentId, editionId, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!documentId || !conferenceId || !editionId) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const created = await complianceService.createAssessment({
        document_id: documentId,
        conference_id: conferenceId,
        edition_id: editionId,
      });
      navigate(`/assessments/${created.id}`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setPollingActive(true);
      }
      setSubmitError(err);
    } finally {
      setSubmitting(false);
    }
  };

  const extractedDocs = (docs.data?.items ?? []).filter(
    (d) => d.processing_status === "EXTRACTED",
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Run Compliance Assessment"
        subtitle="Select an extracted & analyzed manuscript and a target conference edition to run deterministic phase5-v1 evaluation."
      />

      {docs.error ? <ErrorAlert error={docs.error} onRetry={docs.refresh} /> : null}
      {confs.error ? <ErrorAlert error={confs.error} onRetry={confs.refresh} /> : null}
      {submitError ? <ErrorAlert error={submitError} title="Assessment Error" /> : null}

      {pollingActive ? (
        <LoadingState message="An assessment for this manuscript and conference edition is currently processing. Reconciling status..." />
      ) : null}

      {docs.loading || confs.loading ? (
        <LoadingState message="Loading manuscripts and conferences..." />
      ) : (
        <form
          onSubmit={handleSubmit}
          className="space-y-5 rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-6"
        >
          <div>
            <label htmlFor="assess-doc" className="block text-sm font-medium text-[#293B50]">
              1. Research Manuscript (EXTRACTED)
            </label>
            <select
              id="assess-doc"
              required
              value={documentId}
              onChange={(e) => setDocumentId(e.target.value)}
              className="mt-1.5 w-full rounded border border-[#D6CEC2] bg-white px-3 py-2 text-sm"
            >
              <option value="">Select a manuscript...</option>
              {extractedDocs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename} ({d.id.slice(0, 8)}…)
                </option>
              ))}
            </select>
            {documentId && analysisReady === false ? (
              <p className="mt-2 rounded border border-[#FDE68A] bg-[#FEF3C7] px-3 py-2 text-xs text-[#92400E]">
                Phase 3 paper analysis has not completed for this manuscript yet.{" "}
                <Link to={`/papers/${documentId}`} className="font-semibold underline">
                  Run Paper Analysis first
                </Link>
                .
              </p>
            ) : null}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="assess-conf" className="block text-sm font-medium text-[#293B50]">
                2. Target Conference
              </label>
              <select
                id="assess-conf"
                required
                value={conferenceId}
                onChange={(e) => {
                  setConferenceId(e.target.value);
                  setEditionId("");
                }}
                className="mt-1.5 w-full rounded border border-[#D6CEC2] bg-white px-3 py-2 text-sm"
              >
                <option value="">Select a conference...</option>
                {(confs.data?.items ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                    {c.acronym ? ` (${c.acronym})` : ""}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="assess-edition" className="block text-sm font-medium text-[#293B50]">
                3. Conference Edition
              </label>
              <select
                id="assess-edition"
                required
                disabled={!conferenceId}
                value={editionId}
                onChange={(e) => setEditionId(e.target.value)}
                className="mt-1.5 w-full rounded border border-[#D6CEC2] bg-white px-3 py-2 text-sm disabled:opacity-50"
              >
                <option value="">Select an edition...</option>
                {editions.map((ed) => (
                  <option key={ed.id} value={ed.id}>
                    {ed.edition_label || ed.year || ed.id}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex items-center justify-end gap-3 border-t border-[#E4DDD3] pt-4">
            <button
              type="submit"
              disabled={
                submitting ||
                pollingActive ||
                !documentId ||
                !conferenceId ||
                !editionId ||
                analysisReady === false
              }
              className="inline-flex items-center gap-2 rounded bg-[#293B50] px-4 py-2 text-sm font-medium text-white hover:bg-[#1E2C3C] disabled:opacity-50"
            >
              <ClipboardCheck className="h-4 w-4" aria-hidden="true" />
              {submitting ? "Evaluating Compliance..." : "Run Compliance Assessment"}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
