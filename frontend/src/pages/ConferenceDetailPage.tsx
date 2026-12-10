import { useEffect, useState } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { StatusBadge } from "../components/common/StatusBadge";
import { useAsync } from "../hooks/useAsync";
import { conferenceService } from "../services/conferenceService";
import type { ConferenceRequirementResponse } from "../types/conference";

export function ConferenceDetailPage() {
  const { conferenceId = "" } = useParams<{ conferenceId: string }>();
  const conf = useAsync(
    (signal) => conferenceService.getById(conferenceId, signal),
    [conferenceId],
  );

  const [selectedEditionId, setSelectedEditionId] = useState<string>("");
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [includeHistory, setIncludeHistory] = useState(false);
  const [additionalUrls, setAdditionalUrls] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [extractError, setExtractError] = useState<unknown>(null);

  useEffect(() => {
    if (conf.data && conf.data.editions.length > 0 && !selectedEditionId) {
      setSelectedEditionId(conf.data.editions[0].id);
    }
  }, [conf.data, selectedEditionId]);

  const runs = useAsync(
    (signal) => conferenceService.listExtractions(conferenceId, selectedEditionId, signal),
    [conferenceId, selectedEditionId],
    Boolean(selectedEditionId),
  );

  const reqs = useAsync(
    (signal) =>
      conferenceService.listRequirements(
        conferenceId,
        selectedEditionId,
        {
          category: categoryFilter || undefined,
          status: statusFilter || undefined,
          includeHistory,
        },
        signal,
      ),
    [conferenceId, selectedEditionId, categoryFilter, statusFilter, includeHistory],
    Boolean(selectedEditionId),
  );

  const sources = useAsync(
    (signal) => conferenceService.listSources(conferenceId, selectedEditionId, signal),
    [conferenceId, selectedEditionId],
    Boolean(selectedEditionId),
  );

  const latestRun = runs.data?.[0];
  const isServerProcessing = latestRun?.status === "PROCESSING";

  useEffect(() => {
    if (!isServerProcessing) return;
    const timer = window.setInterval(() => {
      runs.refresh();
      reqs.refresh();
      sources.refresh();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [isServerProcessing, runs, reqs, sources]);

  const handleExtract = async (refreshMode: boolean) => {
    if (!selectedEditionId) return;
    setExtracting(true);
    setExtractError(null);
    const extra = additionalUrls
      .split(/\r?\n/)
      .map((u) => u.trim())
      .filter(Boolean);
    try {
      await conferenceService.extract(conferenceId, selectedEditionId, {
        refresh: refreshMode,
        additional_urls: extra,
      });
      runs.refresh();
      reqs.refresh();
      sources.refresh();
    } catch (err) {
      setExtractError(err);
      runs.refresh();
    } finally {
      setExtracting(false);
    }
  };

  const reqColumns: DataColumn<ConferenceRequirementResponse>[] = [
    {
      key: "req",
      header: "Requirement",
      render: (r) => (
        <div>
          <p className="font-mono text-xs font-semibold text-[#293B50]">{r.requirement_key}</p>
          <p className="text-xs text-[#526275]">{r.category}</p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Verification",
      render: (r) => (
        <div className="space-y-1">
          <StatusBadge status={r.verification_status} />
          {!r.is_current ? (
            <p className="text-[11px] text-[#526275]">Historical</p>
          ) : null}
        </div>
      ),
    },
    {
      key: "raw",
      header: "Extracted Rule & Evidence",
      render: (r) => (
        <div className="space-y-2 text-xs">
          <p className="text-[#293B50]">{r.raw_text}</p>
          {r.normalized_value ? (
            <p className="font-mono text-[11px] text-[#526275]">
              Normalized: {JSON.stringify(r.normalized_value)}
              {r.unit ? ` (${r.unit})` : ""}
            </p>
          ) : null}
          {r.evidence_items.map((ev) => (
            <div key={ev.id} className="rounded border border-[#E4DDD3] bg-[#F5F1EB] p-2">
              <p className="font-mono text-[11px] text-[#233B59]">{ev.source_url}</p>
              <p className="mt-1 italic text-[#526275]">“{ev.supporting_excerpt}”</p>
            </div>
          ))}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="no-print">
        <Link
          to="/conferences"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#526275] hover:text-[#293B50]"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to Conferences
        </Link>
      </div>

      <PageHeader
        title={conf.data ? `${conf.data.name}${conf.data.acronym ? ` (${conf.data.acronym})` : ""}` : "Conference Detail"}
        subtitle={conf.data?.official_url}
        actions={
          selectedEditionId ? (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={extracting || isServerProcessing}
                onClick={() => handleExtract(Boolean(latestRun))}
                className="inline-flex items-center gap-1.5 rounded bg-[#293B50] px-3.5 py-1.5 text-sm font-medium text-white hover:bg-[#1E2C3C] disabled:opacity-50"
              >
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
                {extracting || isServerProcessing
                  ? "Extracting..."
                  : latestRun
                    ? "Refresh Requirements"
                    : "Extract Requirements"}
              </button>
              <Link
                to={`/assessments/new?conferenceId=${conferenceId}&editionId=${selectedEditionId}`}
                className="rounded border border-[#BFD0E8] bg-[#DCE5F2] px-3 py-1.5 text-sm font-medium text-[#233B59]"
              >
                Assess Paper Against Edition
              </Link>
            </div>
          ) : null
        }
      />

      {conf.error ? <ErrorAlert error={conf.error} onRetry={conf.refresh} /> : null}
      {extractError ? <ErrorAlert error={extractError} title="Extraction Error" /> : null}

      {conf.data ? (
        <div className="grid gap-4 rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4 sm:grid-cols-2">
          <div>
            <label htmlFor="edition-select" className="block text-xs font-medium text-[#293B50]">
              Conference Edition
            </label>
            <select
              id="edition-select"
              value={selectedEditionId}
              onChange={(e) => setSelectedEditionId(e.target.value)}
              className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-1.5 text-sm"
            >
              {conf.data.editions.map((ed) => (
                <option key={ed.id} value={ed.id}>
                  {ed.edition_label || ed.year || ed.id} — {ed.official_url}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="extra-urls" className="block text-xs font-medium text-[#293B50]">
              Optional Additional Official URLs (one per line)
            </label>
            <textarea
              id="extra-urls"
              rows={2}
              value={additionalUrls}
              onChange={(e) => setAdditionalUrls(e.target.value)}
              placeholder="https://example.org/important-dates"
              className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-1.5 text-xs"
            />
          </div>
        </div>
      ) : null}

      {latestRun ? (
        <div className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4 text-xs text-[#526275]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-[#293B50]">
              Latest Extraction Run #{latestRun.run_number}
            </span>
            <StatusBadge status={latestRun.status} />
          </div>
          <p className="mt-1">
            Pages succeeded: {latestRun.pages_succeeded} / {latestRun.pages_attempted} · Reference
            timestamp: <span className="font-mono">{latestRun.reference_timestamp}</span>
          </p>
        </div>
      ) : null}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <select
          aria-label="Filter by category"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1.5 text-xs"
        >
          <option value="">All Categories</option>
          <option value="deadline">Deadline</option>
          <option value="formatting">Formatting</option>
          <option value="submission">Submission</option>
        </select>
        <select
          aria-label="Filter by verification status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1.5 text-xs"
        >
          <option value="">All Statuses</option>
          <option value="VERIFIED">VERIFIED</option>
          <option value="UNCERTAIN">UNCERTAIN</option>
          <option value="CONFLICTING">CONFLICTING</option>
          <option value="EXPIRED">EXPIRED</option>
          <option value="UNKNOWN">UNKNOWN</option>
        </select>
        <label className="flex items-center gap-1.5 text-xs text-[#526275]">
          <input
            type="checkbox"
            checked={includeHistory}
            onChange={(e) => setIncludeHistory(e.target.checked)}
          />
          Include superseded history
        </label>
      </div>

      {reqs.loading ? (
        <LoadingState message="Loading extracted conference requirements..." />
      ) : reqs.error ? (
        <ErrorAlert error={reqs.error} onRetry={reqs.refresh} />
      ) : !reqs.data || reqs.data.length === 0 ? (
        <EmptyState
          title="No Requirements Extracted"
          description="Run requirement extraction on this edition to inspect verified deadlines, formatting rules, and evidence."
        />
      ) : (
        <DataTable
          columns={reqColumns}
          rows={reqs.data}
          rowKey={(r) => r.id}
          caption="Extracted conference requirements"
        />
      )}

      {sources.data && sources.data.length > 0 ? (
        <section className="space-y-2">
          <h2 className="font-serif text-base font-semibold text-[#293B50]">Crawled Sources</h2>
          <ul className="divide-y divide-[#E4DDD3] rounded-md border border-[#E4DDD3] bg-[#FCFBF8] text-xs">
            {sources.data.map((s) => (
              <li key={s.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
                <div>
                  <p className="font-mono text-[#233B59]">{s.url}</p>
                  <p className="text-[#526275]">
                    {s.page_title || s.page_type} · HTTP {s.http_status ?? "—"}
                  </p>
                </div>
                <StatusBadge status={s.fetch_status} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
