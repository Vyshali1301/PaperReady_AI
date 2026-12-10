import { EmptyState } from "../common/EmptyState";
import { StatusBadge } from "../common/StatusBadge";
import type { FindingSchema } from "../../types/analysis";

interface FindingsListProps {
  findings: FindingSchema[];
  emptyMessage?: string;
}

export function FindingsList({
  findings,
  emptyMessage = "No findings recorded for this module.",
}: FindingsListProps) {
  if (findings.length === 0) {
    return <EmptyState title="No Findings" description={emptyMessage} />;
  }

  return (
    <div className="space-y-3">
      {findings.map((f) => (
        <article
          key={`${f.module_name}-${f.finding_id}-${f.location ?? ""}`}
          className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={f.status} />
              <span className="rounded bg-[#F5F1EB] px-2 py-0.5 font-mono text-xs text-[#526275]">
                severity: {f.severity}
              </span>
              {f.confidence ? (
                <span className="rounded bg-[#EADFF0] px-2 py-0.5 text-xs text-[#4B325E]">
                  confidence: {f.confidence}
                </span>
              ) : null}
            </div>
            <span className="font-mono text-xs text-[#526275]">{f.finding_id}</span>
          </div>

          <h3 className="mt-2 text-sm font-semibold text-[#293B50]">{f.short_description}</h3>
          <p className="mt-1 text-sm text-[#526275]">{f.detailed_explanation}</p>

          {f.location ? (
            <p className="mt-2 text-xs text-[#526275]">
              <span className="font-semibold text-[#293B50]">Location:</span> {f.location}
            </p>
          ) : null}

          {f.evidence && f.evidence.length > 0 ? (
            <div className="mt-3 rounded border border-[#E4DDD3] bg-[#F5F1EB]/70 p-2.5">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#526275]">
                Evidence
              </p>
              <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-[#293B50]">
                {f.evidence.map((ev, i) => (
                  <li key={i}>{ev}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {f.limitations ? (
            <p className="mt-2 text-xs italic text-[#526275]">Limitation: {f.limitations}</p>
          ) : null}

          {f.suggested_action ? (
            <p className="mt-2 rounded bg-[#DCEAE5]/50 px-2.5 py-1.5 text-xs text-[#1E4D3B]">
              <span className="font-semibold">Suggested action:</span> {f.suggested_action}
            </p>
          ) : null}
        </article>
      ))}
    </div>
  );
}
