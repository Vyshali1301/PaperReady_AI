import { useState } from "react";
import { GitCompare } from "lucide-react";
import { Link } from "react-router-dom";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { ReadinessBadge } from "../components/common/ReadinessBadge";
import { StatusBadge } from "../components/common/StatusBadge";
import { useAsync } from "../hooks/useAsync";
import { complianceService } from "../services/complianceService";
import type { ComplianceAssessmentSummaryResponse } from "../types/compliance";

export function AssessmentsHistoryPage() {
  const [skip, setSkip] = useState(0);
  const limit = 20;
  const list = useAsync(
    (signal) => complianceService.listAssessments({ skip, limit }, signal),
    [skip],
  );

  const columns: DataColumn<ComplianceAssessmentSummaryResponse>[] = [
    {
      key: "id",
      header: "Assessment",
      render: (a) => (
        <div>
          <Link
            to={`/assessments/${a.id}`}
            className="font-mono text-xs font-semibold text-[#293B50] hover:underline"
          >
            {a.id}
          </Link>
          <p className="text-xs text-[#526275]">
            Rule {a.rule_version} · {a.requirement_snapshot_count} snapshot(s)
          </p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Run / Readiness",
      render: (a) => (
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={a.status} />
          {a.readiness ? <ReadinessBadge category={a.readiness.overall_category} /> : null}
        </div>
      ),
    },
    {
      key: "created",
      header: "Created",
      render: (a) => (
        <span className="text-xs text-[#526275]">{new Date(a.created_at).toLocaleString()}</span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (a) => (
        <div className="flex items-center gap-3 text-xs font-medium">
          <Link to={`/assessments/${a.id}`} className="text-[#233B59] hover:underline">
            View Results
          </Link>
          {a.status === "COMPLETED" ? (
            <Link to={`/assessments/${a.id}/report`} className="text-[#233B59] hover:underline">
              Report
            </Link>
          ) : null}
        </div>
      ),
    },
  ];

  const total = list.data?.total ?? 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Assessment History"
        subtitle="Immutable historical compliance evaluations preserved with their exact conference requirement snapshots."
        actions={
          <div className="flex gap-2">
            <Link
              to="/assessments/compare"
              className="inline-flex items-center gap-1.5 rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1.5 text-sm font-medium text-[#293B50] hover:bg-[#EAE4DA]"
            >
              <GitCompare className="h-4 w-4" aria-hidden="true" />
              Compare Assessments
            </Link>
            <Link
              to="/assessments/new"
              className="rounded bg-[#293B50] px-3.5 py-1.5 text-sm font-medium text-white hover:bg-[#1E2C3C]"
            >
              New Assessment
            </Link>
          </div>
        }
      />

      {list.loading ? (
        <LoadingState message="Loading assessment history..." />
      ) : list.error ? (
        <ErrorAlert error={list.error} onRetry={list.refresh} />
      ) : !list.data || list.data.items.length === 0 ? (
        <EmptyState
          title="No Assessments Recorded"
          description="Run your first compliance assessment to inspect readiness, findings, and recommendations."
        />
      ) : (
        <div className="space-y-3">
          <DataTable
            columns={columns}
            rows={list.data.items}
            rowKey={(a) => a.id}
            caption="Compliance assessment history"
          />
          <div className="flex items-center justify-between text-xs text-[#526275]">
            <span>
              Showing {skip + 1}–{Math.min(skip + list.data.items.length, total)} of {total}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={skip === 0}
                onClick={() => setSkip((s) => Math.max(0, s - limit))}
                className="rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={skip + limit >= total}
                onClick={() => setSkip((s) => s + limit)}
                className="rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
