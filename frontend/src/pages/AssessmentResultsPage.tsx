import { useEffect, useState } from "react";
import { ArrowLeft, FileSpreadsheet } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { ReadinessBadge } from "../components/common/ReadinessBadge";
import { StatusBadge } from "../components/common/StatusBadge";
import { useAsync } from "../hooks/useAsync";
import { complianceService } from "../services/complianceService";

export function AssessmentResultsPage() {
  const { assessmentId = "" } = useParams<{ assessmentId: string }>();
  const assessment = useAsync(
    (signal) => complianceService.getById(assessmentId, signal),
    [assessmentId],
  );

  const [statusFilter, setStatusFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");

  useEffect(() => {
    if (assessment.data?.status !== "PROCESSING") return;
    const timer = window.setInterval(() => {
      assessment.refresh();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [assessment.data?.status, assessment]);

  const data = assessment.data;
  const readiness = data?.readiness;

  const filteredFindings = (data?.findings ?? []).filter((f) => {
    if (statusFilter && f.status !== statusFilter) return false;
    if (categoryFilter && f.category !== categoryFilter) return false;
    return true;
  });

  const categories = Array.from(new Set((data?.findings ?? []).map((f) => f.category)));

  return (
    <div className="space-y-6">
      <div className="no-print">
        <Link
          to="/assessments"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#526275] hover:text-[#293B50]"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to Assessment History
        </Link>
      </div>

      <PageHeader
        title="Compliance Assessment Results"
        subtitle={
          data
            ? `Assessment ${data.id} · Rule Version: ${data.rule_version} · ${data.requirement_snapshot_count} requirement snapshot(s)`
            : "Loading assessment..."
        }
        actions={
          data?.status === "COMPLETED" ? (
            <div className="flex flex-wrap items-center gap-2">
              <Link
                to={`/assessments/${data.id}/review`}
                className="inline-flex items-center gap-1.5 rounded border border-[#293B50] bg-[#FCFBF8] px-3.5 py-1.5 text-sm font-medium text-[#293B50] hover:bg-[#EAE4DA]"
              >
                Open Reviewer
              </Link>
              <Link
                to={`/assessments/${data.id}/report`}
                className="inline-flex items-center gap-1.5 rounded bg-[#293B50] px-3.5 py-1.5 text-sm font-medium text-white hover:bg-[#1E2C3C]"
              >
                <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
                View Full Report
              </Link>
            </div>
          ) : null
        }
      />

      {assessment.loading && !data ? <LoadingState message="Loading compliance assessment..." /> : null}
      {assessment.error ? <ErrorAlert error={assessment.error} onRetry={assessment.refresh} /> : null}

      {data?.status === "PROCESSING" ? (
        <LoadingState message="Assessment is currently processing. Polling for completion..." />
      ) : null}

      {readiness ? (
        <section
          aria-labelledby="readiness-heading"
          className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 id="readiness-heading" className="font-serif text-lg font-semibold text-[#293B50]">
                Publication Readiness
              </h2>
              <p className="mt-1 text-sm text-[#526275]">{readiness.explanation}</p>
            </div>
            <ReadinessBadge category={readiness.overall_category} />
          </div>

          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-[#E4DDD3] pt-4 text-xs sm:grid-cols-5">
            <div>
              <span className="text-[#526275]">PASS:</span>{" "}
              <strong className="text-[#1E4D3B]">{readiness.pass_count}</strong>
            </div>
            <div>
              <span className="text-[#526275]">ISSUE:</span>{" "}
              <strong className="text-[#991B1B]">{readiness.issue_count}</strong>
            </div>
            <div>
              <span className="text-[#526275]">WARNING:</span>{" "}
              <strong className="text-[#92400E]">{readiness.warning_count}</strong>
            </div>
            <div>
              <span className="text-[#526275]">UNKNOWN:</span>{" "}
              <strong className="text-[#4B325E]">{readiness.unknown_count}</strong>
            </div>
            <div>
              <span className="text-[#526275]">N/A:</span>{" "}
              <strong className="text-[#293B50]">{readiness.not_applicable_count}</strong>
            </div>
          </div>

          {(() => {
            const allFindings = data?.findings ?? [];
            const advisoryWarnings = allFindings.filter(
              (f) =>
                f.status === "WARNING" &&
                f.category === "formatting_baseline" &&
                ["IEEE_DEFAULT", "IEEE_PROVISIONAL"].includes(
                  String((f.comparison_details as Record<string, unknown> | null)?.selection_mode ?? ""),
                ),
            ).length;
            const totalWarnings = allFindings.filter((f) => f.status === "WARNING").length;
            if (advisoryWarnings === 0) return null;
            return (
              <div className="mt-3 rounded border border-[#E4DDD3] bg-[#F5F1EB] px-3 py-2 text-xs text-[#526275]">
                <strong className="text-[#293B50]">Reconciled Detailed Findings:</strong>{" "}
                {readiness.warning_count} primary conference/manuscript warning(s) +{" "}
                {advisoryWarnings} default formatting advisory warning(s) ={" "}
                <strong className="text-[#92400E]">{totalWarnings} total WARNING finding(s)</strong>{" "}
                below. Default IEEE formatting advisories are excluded from the primary readiness
                count because no conference-mandated format was confirmed.
              </div>
            );
          })()}

          {readiness.limitations && readiness.limitations.length > 0 ? (
            <div className="mt-4 rounded border border-[#E4DDD3] bg-[#F5F1EB] p-3 text-xs text-[#526275]">
              <p className="font-semibold text-[#293B50]">Documented Limitations</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {readiness.limitations.map((lim, idx) => (
                  <li key={idx}>{lim}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </section>
      ) : null}

      {/* Findings */}
      {data ? (
        <section aria-labelledby="findings-heading" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id="findings-heading" className="font-serif text-lg font-semibold text-[#293B50]">
              Compliance Findings ({filteredFindings.length})
            </h2>
            <div className="flex flex-wrap gap-2">
              <select
                aria-label="Filter findings by status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1.5 text-xs"
              >
                <option value="">All Statuses</option>
                <option value="PASS">PASS</option>
                <option value="ISSUE">ISSUE</option>
                <option value="WARNING">WARNING</option>
                <option value="UNKNOWN">UNKNOWN</option>
                <option value="NOT_APPLICABLE">NOT_APPLICABLE</option>
              </select>
              <select
                aria-label="Filter findings by category"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1.5 text-xs"
              >
                <option value="">All Categories</option>
                {categories.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {filteredFindings.length === 0 ? (
            <EmptyState
              title="No Matching Findings"
              description="Adjust status or category filters to view findings."
            />
          ) : (
            <div className="space-y-3">
              {filteredFindings.map((f) => (
                <article
                  key={f.id}
                  className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={f.status} />
                      <span className="font-mono text-xs font-semibold text-[#293B50]">
                        {f.requirement_key}
                      </span>
                      <span className="text-xs text-[#526275]">({f.category})</span>
                    </div>
                    <span className="font-mono text-[11px] text-[#526275]">
                      {f.rule_id} · {f.rule_version}
                    </span>
                  </div>
                  <p className="mt-2 text-sm text-[#293B50]">{f.explanation}</p>

                  {f.actual_value || f.expected_value ? (
                    <div className="mt-2 grid gap-2 text-xs sm:grid-cols-2">
                      <div className="rounded bg-[#F5F1EB] p-2">
                        <span className="font-semibold text-[#526275]">Actual: </span>
                        <span className="font-mono text-[#293B50]">
                          {f.actual_value ? JSON.stringify(f.actual_value) : "—"}
                        </span>
                      </div>
                      <div className="rounded bg-[#F5F1EB] p-2">
                        <span className="font-semibold text-[#526275]">Expected: </span>
                        <span className="font-mono text-[#293B50]">
                          {f.expected_value ? JSON.stringify(f.expected_value) : "—"}
                        </span>
                      </div>
                    </div>
                  ) : null}

                  {f.limitation ? (
                    <p className="mt-2 text-xs italic text-[#526275]">Limitation: {f.limitation}</p>
                  ) : null}

                  {f.evidence_items.length > 0 ? (
                    <div className="mt-3 space-y-1.5 border-t border-[#E4DDD3] pt-2.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-[#526275]">
                        Provenance Evidence
                      </p>
                      {f.evidence_items.map((ev) => (
                        <div key={ev.id} className="rounded bg-[#F5F1EB] px-2.5 py-1.5 text-xs">
                          <span className="font-mono text-[11px] text-[#233B59]">
                            [{ev.evidence_type}] {ev.source_reference}
                          </span>
                          <p className="mt-0.5 text-[#526275]">{ev.excerpt}</p>
                        </div>
                      ))}
                    </div>
                  ) : null}
                </article>
              ))}
            </div>
          )}
        </section>
      ) : null}

      {/* Recommendations */}
      {data && data.recommendations.length > 0 ? (
        <section aria-labelledby="recs-heading" className="space-y-3">
          <h2 id="recs-heading" className="font-serif text-lg font-semibold text-[#293B50]">
            Prioritized Recommendations ({data.recommendations.length})
          </h2>
          <div className="space-y-3">
            {data.recommendations.map((rec) => (
              <div
                key={rec.id}
                className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded bg-[#DCE5F2] px-2 py-0.5 text-xs font-semibold uppercase text-[#233B59]">
                    {rec.priority} priority · {rec.affected_area}
                  </span>
                  <span className="font-mono text-[11px] text-[#526275]">{rec.rule_id}</span>
                </div>
                <p className="mt-2 text-sm font-medium text-[#293B50]">{rec.suggested_action}</p>
                <p className="mt-1 text-xs text-[#526275]">{rec.explanation}</p>
              </div>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
