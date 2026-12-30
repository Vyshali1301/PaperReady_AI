import { useEffect, useState } from "react";
import { ExternalLink, RefreshCw, ShieldCheck } from "lucide-react";
import { ErrorAlert } from "../common/ErrorAlert";
import { LoadingState } from "../common/LoadingState";
import {
  analysisService,
  type ReferenceVerificationItem,
  type ReferenceVerificationResponse,
} from "../../services/analysisService";

interface ReferenceVerificationPanelProps {
  documentId: string;
  initialTotalReferences?: number;
  onVerified?: (res: ReferenceVerificationResponse) => void;
}

const STATUS_BADGE_MAP: Record<string, string> = {
  VERIFIED: "bg-[#DCFCE7] text-[#166534] border-[#BBF7D0]",
  METADATA_MISMATCH: "bg-[#FEE2E2] text-[#991B1B] border-[#FECACA]",
  PARTIALLY_VERIFIED: "bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]",
  NOT_FOUND: "bg-[#F3F4F6] text-[#374151] border-[#D1D5DB]",
  CONFLICTING_RECORDS: "bg-[#FFEDD5] text-[#9A3412] border-[#FED7AA]",
  VERIFICATION_UNAVAILABLE: "bg-[#E0E7FF] text-[#3730A3] border-[#C7D2FE]",
};

export function ReferenceVerificationPanel({
  documentId,
  initialTotalReferences,
  onVerified,
}: ReferenceVerificationPanelProps) {
  const [data, setData] = useState<ReferenceVerificationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    analysisService
      .getReferenceVerifications(documentId, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setData(res);
          setError(null);
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [documentId]);

  const handleVerify = async (useCache = true, retryIncompleteOnly = false) => {
    setVerifying(true);
    setError(null);
    try {
      const res = await analysisService.verifyReferences(documentId, useCache, retryIncompleteOnly);
      setData(res);
      onVerified?.(res);
    } catch (err) {
      setError(err);
    } finally {
      setVerifying(false);
    }
  };

  if (loading) {
    return <LoadingState message="Loading reference verification records..." />;
  }

  const items: ReferenceVerificationItem[] = data?.items ?? [];
  const summary = data?.summary;

  return (
    <div className="space-y-4 rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-serif text-lg font-semibold text-[#293B50]">
            Scholarly Reference Verification
          </h3>
          <p className="text-xs text-[#526275]">
            Every extracted reference is checked against Crossref, OpenAlex, Semantic Scholar, and the DOI resolver.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={verifying}
            onClick={() => handleVerify(true)}
            className="inline-flex items-center gap-1.5 rounded bg-[#233B59] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1B2E46] disabled:opacity-50"
          >
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            {verifying
              ? "Verifying References..."
              : items.length > 0
                ? "Re-verify All References"
                : "Verify All References Online"}
          </button>
          {items.length > 0 && ((summary?.VERIFICATION_UNAVAILABLE ?? 0) > 0 || (initialTotalReferences ?? 0) > items.length) ? (
            <button
              type="button"
              disabled={verifying}
              onClick={() => handleVerify(true, true)}
              className="inline-flex items-center gap-1 rounded border border-[#C7D2FE] bg-[#EEF2FF] px-2.5 py-1.5 text-xs font-medium text-[#3730A3] hover:bg-[#E0E7FF] disabled:opacity-50"
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              Retry Incomplete
            </button>
          ) : null}
          {items.length > 0 ? (
            <button
              type="button"
              disabled={verifying}
              onClick={() => handleVerify(false, false)}
              className="inline-flex items-center gap-1 rounded border border-[#D6CEC2] bg-white px-2.5 py-1.5 text-xs font-medium text-[#293B50] hover:bg-[#F3EFE8] disabled:opacity-50"
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              Fresh Check
            </button>
          ) : null}
        </div>
      </div>

      {error ? <ErrorAlert error={error} title="Reference Verification Error" /> : null}
      {verifying ? (
        <LoadingState message="Querying Crossref, OpenAlex, Semantic Scholar, and doi.org for every reference..." />
      ) : null}

      {summary && summary.total_references > 0 ? (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
          {[
            ["Total", summary.total_references, "text-[#293B50]"],
            ["Verified", summary.VERIFIED, "text-[#166534]"],
            ["Mismatches", summary.METADATA_MISMATCH, "text-[#991B1B]"],
            ["Partial", summary.PARTIALLY_VERIFIED, "text-[#92400E]"],
            ["Not Found", summary.NOT_FOUND, "text-[#374151]"],
            ["Conflicting", summary.CONFLICTING_RECORDS, "text-[#9A3412]"],
            ["Unavailable", summary.VERIFICATION_UNAVAILABLE, "text-[#3730A3]"],
          ].map(([label, val, cls]) => (
            <div key={String(label)} className="rounded border border-[#E4DDD3] bg-white px-3 py-2">
              <p className="text-[11px] text-[#526275]">{label}</p>
              <p className={`text-base font-semibold ${cls}`}>{val}</p>
            </div>
          ))}
        </div>
      ) : (
        <p className="rounded border border-[#E4DDD3] bg-white p-3 text-xs text-[#526275]">
          {initialTotalReferences
            ? `${initialTotalReferences} reference(s) detected. Click "Verify All References Online" to check them against scholarly databases.`
            : "No verification records persisted yet. Click 'Verify All References Online' after document analysis."}
        </p>
      )}

      {items.length > 0 ? (
        <div className="space-y-3">
          {items.map((item) => {
            const badgeClass =
              STATUS_BADGE_MAP[item.verification_status] ??
              "bg-[#F3F4F6] text-[#374151] border-[#D1D5DB]";
            const matched = item.matched_record as Record<string, unknown> | null;
            return (
              <div
                key={item.id}
                className="space-y-2 rounded border border-[#E4DDD3] bg-white p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-semibold text-[#293B50]">{item.ref_id}</span>
                    <span className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${badgeClass}`}>
                      {item.verification_status}
                    </span>
                    {item.source_provider ? (
                      <span className="rounded bg-[#EFF4FA] px-2 py-0.5 text-[11px] text-[#233B59]">
                        Source: {item.source_provider}
                      </span>
                    ) : null}
                    {item.is_cached ? (
                      <span className="rounded bg-[#F3EFE8] px-1.5 py-0.5 text-[10px] text-[#526275]">
                        Cached
                      </span>
                    ) : null}
                  </div>
                  {item.source_url ? (
                    <a
                      href={item.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-[#233B59] hover:underline"
                    >
                      View Record
                      <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </a>
                  ) : null}
                </div>

                <p className="text-[#293B50]">{item.raw_text}</p>

                <div className="grid gap-1 text-[11px] text-[#526275] sm:grid-cols-2">
                  <div>
                    <span className="font-medium text-[#293B50]">Extracted Title:</span>{" "}
                    {item.extracted_title || "—"}
                  </div>
                  <div>
                    <span className="font-medium text-[#293B50]">Authors / Year:</span>{" "}
                    {item.extracted_authors || "—"} ({item.extracted_year || "—"})
                  </div>
                  <div>
                    <span className="font-medium text-[#293B50]">DOI:</span>{" "}
                    {item.extracted_doi || "None"}
                    {item.doi_resolves === true ? " (Resolves)" : item.doi_resolves === false ? " (Unresolved)" : ""}
                  </div>
                  {matched?.title ? (
                    <div>
                      <span className="font-medium text-[#293B50]">Candidate Title:</span>{" "}
                      {String(matched.title)} ({String(matched.year ?? "—")})
                    </div>
                  ) : null}
                  {item.identity_evidence ? (
                    <div className="sm:col-span-2">
                      <span className="font-medium text-[#293B50]">Identity Evidence:</span>{" "}
                      Title sim {(Number(item.identity_evidence.title_similarity ?? 0) * 100).toFixed(0)}% • Author overlap{" "}
                      {(Number(item.identity_evidence.author_overlap_score ?? 0) * 100).toFixed(0)}%
                      {item.identity_evidence.author_comparison?.candidate_authors
                        ? ` • Candidate Authors: ${item.identity_evidence.author_comparison.candidate_authors}`
                        : ""}
                    </div>
                  ) : null}
                </div>

                {item.mismatched_fields.length > 0 ? (
                  <div className="rounded border border-[#FECACA] bg-[#FEF2F2] p-2 text-[11px] text-[#991B1B]">
                    <span className="font-semibold">Mismatched Fields:</span>{" "}
                    {item.mismatched_fields
                      .map((m) => `${m.field} (cited: "${m.cited ?? ""}" vs published: "${m.published ?? ""}")`)
                      .join(" • ")}
                  </div>
                ) : null}

                <p className="text-[11px] text-[#526275]">{item.explanation}</p>
                {item.providers_checked && item.providers_checked.length > 0 ? (
                  <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-[10px] text-[#526275]">
                    <span className="font-medium text-[#293B50]">Providers:</span>
                    {item.providers_checked.map((pc, pIdx) => (
                      <span
                        key={`${item.id}-prov-${pIdx}`}
                        title={[
                          pc.query ? `Query: ${pc.query}` : null,
                          pc.timestamp ? `Checked: ${pc.timestamp}` : null,
                          pc.error ? `Error: ${pc.error}` : null,
                        ]
                          .filter(Boolean)
                          .join(" | ")}
                        className={`rounded border px-1.5 py-0.5 ${
                          pc.reachable
                            ? "border-[#D6CEC2] bg-[#FCFBF8] text-[#293B50]"
                            : "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
                        }`}
                      >
                        {pc.provider}: {pc.reachable ? `${pc.hits} hit${pc.hits === 1 ? "" : "s"}` : pc.error || "unavailable"}
                      </span>
                    ))}
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
