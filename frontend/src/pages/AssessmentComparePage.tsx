import { useState } from "react";
import { GitCompare } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { ReadinessBadge } from "../components/common/ReadinessBadge";
import { useAsync } from "../hooks/useAsync";
import { complianceService } from "../services/complianceService";
import type { AssessmentComparisonResponse } from "../types/compliance";

export function AssessmentComparePage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [baselineId, setBaselineId] = useState(searchParams.get("baseline_id") || "");
  const [targetId, setTargetId] = useState(searchParams.get("target_id") || "");
  const [diff, setDiff] = useState<AssessmentComparisonResponse | null>(null);
  const [comparing, setComparing] = useState(false);
  const [compareError, setCompareError] = useState<unknown>(null);

  const list = useAsync(
    (signal) => complianceService.listAssessments({ skip: 0, limit: 100 }, signal),
    [],
  );

  const handleCompare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!baselineId || !targetId) return;
    setComparing(true);
    setCompareError(null);
    setSearchParams({ baseline_id: baselineId, target_id: targetId });
    try {
      const res = await complianceService.compare(baselineId, targetId);
      setDiff(res);
    } catch (err) {
      setCompareError(err);
      setDiff(null);
    } finally {
      setComparing(false);
    }
  };

  const completed = (list.data?.items ?? []).filter((a) => a.status === "COMPLETED");

  return (
    <div className="space-y-6">
      <PageHeader
        title="Compare Assessments"
        subtitle="Compare two historical assessment snapshots without re-evaluating rules."
      />

      {list.error ? <ErrorAlert error={list.error} onRetry={list.refresh} /> : null}
      {compareError ? <ErrorAlert error={compareError} title="Comparison Failed" /> : null}

      {list.loading ? (
        <LoadingState message="Loading available assessments..." />
      ) : completed.length < 2 ? (
        <EmptyState
          title="At Least Two Completed Assessments Required"
          description="Run at least two compliance assessments to compare readiness, finding status changes, and requirement snapshots."
        />
      ) : (
        <form
          onSubmit={handleCompare}
          className="grid gap-4 rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-5 sm:grid-cols-3 sm:items-end"
        >
          <div>
            <label htmlFor="baseline-select" className="block text-xs font-medium text-[#293B50]">
              Baseline Assessment
            </label>
            <select
              id="baseline-select"
              required
              value={baselineId}
              onChange={(e) => setBaselineId(e.target.value)}
              className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-1.5 text-xs"
            >
              <option value="">Select baseline...</option>
              {completed.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.id.slice(0, 8)}… — {a.readiness?.overall_category ?? a.status} (
                  {new Date(a.created_at).toLocaleDateString()})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="target-select" className="block text-xs font-medium text-[#293B50]">
              Target Assessment
            </label>
            <select
              id="target-select"
              required
              value={targetId}
              onChange={(e) => setTargetId(e.target.value)}
              className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-1.5 text-xs"
            >
              <option value="">Select target...</option>
              {completed.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.id.slice(0, 8)}… — {a.readiness?.overall_category ?? a.status} (
                  {new Date(a.created_at).toLocaleDateString()})
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={comparing || !baselineId || !targetId}
            className="inline-flex items-center justify-center gap-1.5 rounded bg-[#293B50] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            <GitCompare className="h-4 w-4" aria-hidden="true" />
            {comparing ? "Comparing..." : "Compare Snapshots"}
          </button>
        </form>
      )}

      {diff ? (
        <div className="space-y-4">
          <section className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-5">
            <h2 className="font-serif text-base font-semibold text-[#293B50]">
              Readiness Category Change
            </h2>
            <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
              <ReadinessBadge category={diff.readiness_change.baseline_category ?? "UNKNOWN"} />
              <span className="text-[#526275]">→</span>
              <ReadinessBadge category={diff.readiness_change.target_category ?? "UNKNOWN"} />
              <span className="text-xs text-[#526275]">
                ({diff.readiness_change.changed ? "Changed" : "Unchanged"})
              </span>
            </div>
          </section>

          <div className="grid gap-4 md:grid-cols-2">
            <section className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
              <h3 className="font-serif text-sm font-semibold text-[#293B50]">
                Changed Finding Statuses ({diff.changed_statuses.length})
              </h3>
              <pre className="mt-2 max-h-60 overflow-auto rounded bg-[#F5F1EB] p-3 font-mono text-xs">
                {JSON.stringify(diff.changed_statuses, null, 2)}
              </pre>
            </section>

            <section className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
              <h3 className="font-serif text-sm font-semibold text-[#293B50]">
                Changed Requirement Snapshots ({diff.changed_requirement_snapshots.length})
              </h3>
              <pre className="mt-2 max-h-60 overflow-auto rounded bg-[#F5F1EB] p-3 font-mono text-xs">
                {JSON.stringify(diff.changed_requirement_snapshots, null, 2)}
              </pre>
            </section>

            <section className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
              <h3 className="font-serif text-sm font-semibold text-[#293B50]">
                New Findings ({diff.new_findings.length}) &amp; Resolved ({diff.resolved_findings.length})
              </h3>
              <pre className="mt-2 max-h-60 overflow-auto rounded bg-[#F5F1EB] p-3 font-mono text-xs">
                {JSON.stringify(
                  { new_findings: diff.new_findings, resolved_findings: diff.resolved_findings },
                  null,
                  2,
                )}
              </pre>
            </section>

            <section className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
              <h3 className="font-serif text-sm font-semibold text-[#293B50]">
                Recommendation Changes (+{diff.added_recommendations.length} / -
                {diff.removed_recommendations.length})
              </h3>
              <pre className="mt-2 max-h-60 overflow-auto rounded bg-[#F5F1EB] p-3 font-mono text-xs">
                {JSON.stringify(
                  {
                    added: diff.added_recommendations,
                    removed: diff.removed_recommendations,
                  },
                  null,
                  2,
                )}
              </pre>
            </section>
          </div>
        </div>
      ) : null}
    </div>
  );
}
