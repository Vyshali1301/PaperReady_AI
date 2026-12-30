import { ArrowLeft, Download, Printer } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { ReadinessBadge } from "../components/common/ReadinessBadge";
import { StatusBadge } from "../components/common/StatusBadge";
import { useAsync } from "../hooks/useAsync";
import { complianceService } from "../services/complianceService";

export function ReportPage() {
  const { assessmentId = "" } = useParams<{ assessmentId: string }>();
  const report = useAsync(
    (signal) => complianceService.getReport(assessmentId, signal),
    [assessmentId],
  );

  const handleDownloadJson = () => {
    if (!report.data) return;
    const blob = new Blob([JSON.stringify(report.data, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `paperready-compliance-report-${assessmentId.slice(0, 8)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const r = report.data;
  const meta = r?.assessment_metadata ?? {};
  const readiness = r?.readiness;

  return (
    <div className="space-y-6">
      <div className="no-print">
        <Link
          to={`/assessments/${assessmentId}`}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#526275] hover:text-[#293B50]"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to Assessment Results
        </Link>
      </div>

      <PageHeader
        title="Compliance & Readiness Report"
        subtitle={
          r
            ? `${String(r.document.original_filename ?? "")} vs ${String(r.conference.name ?? "")} (${String(r.conference.edition_label ?? r.conference.year ?? "")})`
            : "Loading structured JSON report..."
        }
        actions={
          r ? (
            <>
              <Link
                to={`/assessments/${assessmentId}/review`}
                className="inline-flex items-center gap-1.5 rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1.5 text-sm font-medium text-[#293B50] hover:bg-[#EAE4DA]"
              >
                Open Manuscript Reviewer
              </Link>
              <button
                type="button"
                onClick={handleDownloadJson}
                className="inline-flex items-center gap-1.5 rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1.5 text-sm font-medium text-[#293B50] hover:bg-[#EAE4DA]"
              >
                <Download className="h-4 w-4" aria-hidden="true" />
                Export JSON
              </button>
              <button
                type="button"
                onClick={() => window.print()}
                className="inline-flex items-center gap-1.5 rounded bg-[#293B50] px-3.5 py-1.5 text-sm font-medium text-white hover:bg-[#1E2C3C]"
              >
                <Printer className="h-4 w-4" aria-hidden="true" />
                Print / Save as PDF
              </button>
            </>
          ) : null
        }
      />

      {report.loading ? <LoadingState message="Generating report view..." /> : null}
      {report.error ? <ErrorAlert error={report.error} onRetry={report.refresh} /> : null}

      {r ? (
        <div className="space-y-6">
          {meta.disclaimer ? (
            <div className="print-break-avoid rounded-md border border-[#D8C5E3] bg-[#EADFF0]/50 p-4 text-xs text-[#4B325E]">
              <strong>Disclaimer:</strong> {String(meta.disclaimer)}
            </div>
          ) : null}

          {readiness ? (
            <section className="print-break-avoid rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="font-serif text-lg font-semibold text-[#293B50]">
                  Readiness Summary
                </h2>
                <ReadinessBadge category={String(readiness.overall_category ?? "UNKNOWN")} />
              </div>
              <p className="mt-2 text-sm text-[#526275]">{String(readiness.explanation ?? "")}</p>
              <div className="mt-3 grid grid-cols-2 gap-2 border-t border-[#E4DDD3] pt-3 text-xs sm:grid-cols-5">
                <div>
                  <span className="text-[#526275]">PASS:</span>{" "}
                  <strong className="text-[#1E4D3B]">{String(readiness.pass_count ?? 0)}</strong>
                </div>
                <div>
                  <span className="text-[#526275]">ISSUE:</span>{" "}
                  <strong className="text-[#991B1B]">{String(readiness.issue_count ?? 0)}</strong>
                </div>
                <div>
                  <span className="text-[#526275]">WARNING:</span>{" "}
                  <strong className="text-[#92400E]">{String(readiness.warning_count ?? 0)}</strong>
                </div>
                <div>
                  <span className="text-[#526275]">UNKNOWN:</span>{" "}
                  <strong className="text-[#4B325E]">{String(readiness.unknown_count ?? 0)}</strong>
                </div>
                <div>
                  <span className="text-[#526275]">N/A:</span>{" "}
                  <strong className="text-[#293B50]">{String(readiness.not_applicable_count ?? 0)}</strong>
                </div>
              </div>
              {(() => {
                const bd = (readiness as Record<string, unknown>).breakdown as Record<string, number> | undefined;
                if (!bd || !bd.advisory_warnings) return null;
                return (
                  <p className="mt-2 text-xs text-[#526275]">
                    <strong>Detailed Warning Breakdown:</strong> {bd.conference_warnings ?? 0} conference +{" "}
                    {bd.intrinsic_warnings ?? 0} manuscript-quality + {bd.advisory_warnings} default
                    formatting advisory = <strong>{bd.total_detailed_warnings} total WARNING findings</strong>{" "}
                    (default formatting advisories are tracked separately from confirmed conference issues).
                  </p>
                );
              })()}
            </section>
          ) : null}

          <section className="space-y-4">
            <h2 className="font-serif text-lg font-semibold text-[#293B50]">
              Findings by Category
            </h2>
            {Object.entries(r.findings_by_category).map(([category, items]) => (
              <div
                key={category}
                className="print-break-avoid rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4"
              >
                <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#526275]">
                  {category} ({items.length})
                </h3>
                <ul className="mt-3 divide-y divide-[#E4DDD3] text-sm">
                  {items.map((item) => (
                    <li key={String(item.id)} className="py-2.5">
                      <div className="flex items-center gap-2">
                        <StatusBadge status={String(item.status)} />
                        <span className="font-mono text-xs font-semibold text-[#293B50]">
                          {String(item.requirement_key)}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-[#293B50]">{String(item.explanation)}</p>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </section>

          {r.formatting_standard ? (
            <section className="print-break-avoid rounded-md border border-[#BFD0E8] bg-[#EFF4FA] p-4 text-xs text-[#233B59]">
              <h2 className="font-serif text-base font-semibold text-[#293B50]">
                Selected Formatting Standard
              </h2>
              <p className="mt-1">
                Standard: <strong>{String(r.formatting_standard.formatting_standard ?? "IEEE")}</strong>{" "}
                ({String(r.formatting_standard.selection_mode ?? "DEFAULT")})
                {r.formatting_standard.is_provisional ? " — Provisional baseline" : ""}
              </p>
            </section>
          ) : null}

          {r.reference_verification_summary ? (
            <section className="print-break-avoid rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
              <h2 className="font-serif text-base font-semibold text-[#293B50]">
                Scholarly Reference Verification Summary
              </h2>
              <div className="mt-2 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4 lg:grid-cols-7">
                {Object.entries(r.reference_verification_summary).map(([k, v]) => (
                  <div key={k} className="rounded border border-[#E4DDD3] bg-white px-2.5 py-1.5">
                    <p className="text-[10px] text-[#526275]">{k}</p>
                    <p className="font-semibold text-[#293B50]">{String(v)}</p>
                  </div>
                ))}
              </div>
            </section>
          ) : null}

          {r.limitations.length > 0 ? (
            <section className="print-break-avoid rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
              <h2 className="font-serif text-base font-semibold text-[#293B50]">
                Report Limitations
              </h2>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-[#526275]">
                {r.limitations.map((lim, i) => (
                  <li key={i}>{lim}</li>
                ))}
              </ul>
            </section>
          ) : null}

          <section className="print-break-avoid rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4">
            <h2 className="font-serif text-base font-semibold text-[#293B50]">
              Evidence References ({r.evidence_references.length})
            </h2>
            <ul className="mt-2 space-y-1.5 text-xs">
              {r.evidence_references.map((ev, i) => (
                <li key={i} className="rounded bg-[#F5F1EB] p-2">
                  <span className="font-mono text-[#233B59]">
                    [{String(ev.evidence_type)}] {String(ev.source_reference)}
                  </span>
                  <p className="mt-0.5 text-[#526275]">{String(ev.excerpt)}</p>
                </li>
              ))}
            </ul>
          </section>
        </div>
      ) : null}
    </div>
  );
}
