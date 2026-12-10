import { useEffect } from "react";
import { ArrowRight, ClipboardCheck, FileText, Globe } from "lucide-react";
import { Link } from "react-router-dom";
import { CapabilityBadge, type CapabilityLevel } from "../components/common/CapabilityBadge";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { ReadinessBadge } from "../components/common/ReadinessBadge";
import { StatusBadge } from "../components/common/StatusBadge";
import { useAsync } from "../hooks/useAsync";
import { useSystemStatus } from "../hooks/useSystemStatus";
import { complianceService } from "../services/complianceService";
import { conferenceService } from "../services/conferenceService";
import { documentService } from "../services/documentService";

function mapModuleCapability(id: string, status: string): CapabilityLevel {
  if (id === "document_formatting" || status === "in_progress") {
    return "Partially Available";
  }
  if (id === "image_analysis" || status === "planned") {
    return "Not Yet Supported";
  }
  if (status === "implemented") {
    return "Available";
  }
  return "Unknown";
}

export function DashboardPage() {
  const sys = useSystemStatus();
  const docs = useAsync((signal) => documentService.list(0, 5, signal), []);
  const confs = useAsync((signal) => conferenceService.list(0, 5, signal), []);
  const assessments = useAsync(
    (signal) => complianceService.listAssessments({ skip: 0, limit: 5 }, signal),
    [],
  );

  useEffect(() => {
    if (!sys.data?.database_connected) return;
    if (docs.error) docs.refresh();
    if (confs.error) confs.refresh();
    if (assessments.error) assessments.refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sys.data?.database_connected]);

  return (
    <div className="space-y-8">
      <PageHeader
        title="Pre-Submission Workspace"
        subtitle="Evaluate DOCX manuscripts against verified conference requirements with deterministic, evidence-backed findings."
        actions={
          <>
            <Link
              to="/papers"
              className="inline-flex items-center gap-1.5 rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1.5 text-sm font-medium text-[#293B50] hover:bg-[#EAE4DA]"
            >
              <FileText className="h-4 w-4" aria-hidden="true" />
              Upload Paper
            </Link>
            <Link
              to="/conferences"
              className="inline-flex items-center gap-1.5 rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1.5 text-sm font-medium text-[#293B50] hover:bg-[#EAE4DA]"
            >
              <Globe className="h-4 w-4" aria-hidden="true" />
              Add Conference
            </Link>
            <Link
              to="/assessments/new"
              className="inline-flex items-center gap-1.5 rounded bg-[#293B50] px-3.5 py-1.5 text-sm font-medium text-white hover:bg-[#1E2C3C]"
            >
              <ClipboardCheck className="h-4 w-4" aria-hidden="true" />
              New Assessment
            </Link>
          </>
        }
      />

      {sys.error ? (
        <ErrorAlert error={sys.error} title="Backend Unavailable" onRetry={sys.refresh} />
      ) : null}

      {/* Real Database Counts */}
      <section aria-label="Workspace summary" className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
          <p className="text-xs font-medium uppercase tracking-wider text-[#526275]">
            Uploaded Manuscripts
          </p>
          <p className="mt-1 font-serif text-2xl font-semibold text-[#293B50]">
            {docs.loading ? "—" : docs.data?.total ?? 0}
          </p>
          <Link
            to="/papers"
            className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-[#233B59] hover:underline"
          >
            Manage papers <ArrowRight className="h-3 w-3" aria-hidden="true" />
          </Link>
        </div>

        <div className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
          <p className="text-xs font-medium uppercase tracking-wider text-[#526275]">
            Registered Conferences
          </p>
          <p className="mt-1 font-serif text-2xl font-semibold text-[#293B50]">
            {confs.loading ? "—" : confs.data?.total ?? 0}
          </p>
          <Link
            to="/conferences"
            className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-[#233B59] hover:underline"
          >
            Explore requirements <ArrowRight className="h-3 w-3" aria-hidden="true" />
          </Link>
        </div>

        <div className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
          <p className="text-xs font-medium uppercase tracking-wider text-[#526275]">
            Compliance Assessments
          </p>
          <p className="mt-1 font-serif text-2xl font-semibold text-[#293B50]">
            {assessments.loading ? "—" : assessments.data?.total ?? 0}
          </p>
          <Link
            to="/assessments"
            className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-[#233B59] hover:underline"
          >
            View history <ArrowRight className="h-3 w-3" aria-hidden="true" />
          </Link>
        </div>
      </section>

      {/* Recent Papers & Recent Assessments */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section aria-labelledby="recent-papers-heading" className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 id="recent-papers-heading" className="font-serif text-lg font-semibold text-[#293B50]">
              Recent Manuscripts
            </h2>
            <Link to="/papers" className="text-xs font-medium text-[#233B59] hover:underline">
              View all
            </Link>
          </div>
          {docs.loading ? (
            <LoadingState message="Loading manuscripts..." />
          ) : docs.error ? (
            <ErrorAlert error={docs.error} onRetry={docs.refresh} />
          ) : !docs.data || docs.data.items.length === 0 ? (
            <EmptyState
              title="No manuscripts uploaded"
              description="Upload a DOCX manuscript to inspect extracted text and run paper analysis."
              action={
                <Link
                  to="/papers"
                  className="rounded bg-[#293B50] px-3 py-1.5 text-xs font-medium text-white"
                >
                  Upload DOCX
                </Link>
              }
            />
          ) : (
            <ul className="divide-y divide-[#E4DDD3] rounded-md border border-[#E4DDD3] bg-[#FCFBF8]">
              {docs.data.items.map((doc) => (
                <li key={doc.id} className="flex items-center justify-between gap-3 px-4 py-3">
                  <div className="min-w-0">
                    <Link
                      to={`/papers/${doc.id}`}
                      className="block truncate text-sm font-medium text-[#293B50] hover:underline"
                    >
                      {doc.original_filename}
                    </Link>
                    <p className="text-xs text-[#526275]">
                      {(doc.file_size / 1024).toFixed(1)} KB ·{" "}
                      {new Date(doc.upload_timestamp).toLocaleDateString()}
                    </p>
                  </div>
                  <StatusBadge status={doc.processing_status} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section aria-labelledby="recent-assessments-heading" className="space-y-3">
          <div className="flex items-center justify-between">
            <h2
              id="recent-assessments-heading"
              className="font-serif text-lg font-semibold text-[#293B50]"
            >
              Recent Compliance Assessments
            </h2>
            <Link to="/assessments" className="text-xs font-medium text-[#233B59] hover:underline">
              View all
            </Link>
          </div>
          {assessments.loading ? (
            <LoadingState message="Loading assessments..." />
          ) : assessments.error ? (
            <ErrorAlert error={assessments.error} onRetry={assessments.refresh} />
          ) : !assessments.data || assessments.data.items.length === 0 ? (
            <EmptyState
              title="No assessments run yet"
              description="Select an analyzed manuscript and a conference edition to evaluate compliance."
              action={
                <Link
                  to="/assessments/new"
                  className="rounded bg-[#293B50] px-3 py-1.5 text-xs font-medium text-white"
                >
                  Run Assessment
                </Link>
              }
            />
          ) : (
            <ul className="divide-y divide-[#E4DDD3] rounded-md border border-[#E4DDD3] bg-[#FCFBF8]">
              {assessments.data.items.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 px-4 py-3">
                  <div className="min-w-0">
                    <Link
                      to={`/assessments/${item.id}`}
                      className="block font-mono text-xs font-medium text-[#293B50] hover:underline"
                    >
                      {item.id.slice(0, 8)}… ({item.rule_version})
                    </Link>
                    <p className="text-xs text-[#526275]">
                      {item.requirement_snapshot_count} snapshot(s) ·{" "}
                      {new Date(item.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {item.readiness ? (
                      <ReadinessBadge category={item.readiness.overall_category} />
                    ) : (
                      <StatusBadge status={item.status} />
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* Eight Analysis Modules Capability Overview */}
      <section aria-labelledby="modules-overview-heading" className="space-y-3">
        <div>
          <h2 id="modules-overview-heading" className="font-serif text-lg font-semibold text-[#293B50]">
            Eight-Module Analysis Architecture
          </h2>
          <p className="text-sm text-[#526275]">
            Live capability status reported by the backend module registry. Unsupported checks are
            never marked as verified.
          </p>
        </div>
        {sys.loading ? (
          <LoadingState message="Loading module registry..." />
        ) : sys.data?.modules ? (
          <div className="grid gap-3 md:grid-cols-2">
            {sys.data.modules.map((mod) => (
              <div
                key={mod.id}
                className="flex items-start justify-between gap-3 rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4"
              >
                <div>
                  <h3 className="text-sm font-semibold text-[#293B50]">{mod.name}</h3>
                  <p className="mt-1 text-xs text-[#526275]">{mod.description}</p>
                </div>
                <CapabilityBadge level={mapModuleCapability(mod.id, mod.status)} />
              </div>
            ))}
          </div>
        ) : null}
      </section>
    </div>
  );
}
