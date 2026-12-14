import { AlertCircle, CheckCircle2, MapPin, MessageSquare } from "lucide-react";
import type {
  DocumentLocationAnchorResponse,
  FindingAnnotationResponse,
} from "../../types/annotation";
import type { FindingSchema } from "../../types/analysis";

export interface UnifiedReviewFinding {
  finding_id: string;
  title: string;
  analysis_module: string;
  severity: string;
  finding_status: string;
  explanation: string;
  evidence: string | null;
  suggested_action: string | null;
  annotation_status: string;
  skip_reason: string | null;
  comment_text: string | null;
  exact_excerpt: string | null;
  page_number: number | null;
  paragraph_index: number | null;
  bbox: number[] | null;
  section_name: string | null;
  matching_method: string;
}

interface FindingsReviewPanelProps {
  findings: UnifiedReviewFinding[];
  selectedFindingId: string | null;
  onSelectFinding: (item: UnifiedReviewFinding) => void;
  moduleFilter: string;
  onModuleFilterChange: (val: string) => void;
  severityFilter: string;
  onSeverityFilterChange: (val: string) => void;
  statusFilter: "all" | "applied" | "skipped";
  onStatusFilterChange: (val: "all" | "applied" | "skipped") => void;
}

const SEVERITY_BADGE: Record<string, string> = {
  high: "bg-[#FEE2E2] text-[#991B1B] border-[#FCA5A5]",
  medium: "bg-[#FEF3C7] text-[#92400E] border-[#FCD34D]",
  low: "bg-[#DCE8F2] text-[#2B5B84] border-[#B8CDE0]",
  info: "bg-[#EAE4DA] text-[#526275] border-[#D6CEC2]",
};

export function buildUnifiedReviewFindings(
  annotations: FindingAnnotationResponse[],
  anchors: DocumentLocationAnchorResponse[],
  phase3Findings: FindingSchema[],
): UnifiedReviewFinding[] {
  const phase3Map = new Map<string, FindingSchema>();
  for (const f of phase3Findings) {
    phase3Map.set(f.finding_id, f);
  }
  const anchorMap = new Map<string, DocumentLocationAnchorResponse>();
  for (const a of anchors) {
    anchorMap.set(a.id, a);
    if (!anchorMap.has(a.finding_id)) {
      anchorMap.set(a.finding_id, a);
    }
  }

  if (annotations.length > 0) {
    return annotations.map((ann) => {
      const p3 = phase3Map.get(ann.finding_id);
      const anc = (ann.anchor_id ? anchorMap.get(ann.anchor_id) : undefined) ?? anchorMap.get(ann.finding_id);
      return {
        finding_id: ann.finding_id,
        title: p3?.short_description ?? ann.finding_id,
        analysis_module: ann.analysis_module,
        severity: ann.severity,
        finding_status: p3?.status ?? anc?.issue_category ?? ann.annotation_status,
        explanation: p3?.detailed_explanation ?? anc?.explanation ?? ann.comment_text ?? "",
        evidence: p3?.evidence?.slice(0, 2).join("; ") ?? ann.exact_excerpt ?? null,
        suggested_action: p3?.suggested_action ?? null,
        annotation_status: ann.annotation_status,
        skip_reason: ann.reason,
        comment_text: ann.comment_text,
        exact_excerpt: ann.exact_excerpt,
        page_number: ann.page_number ?? anc?.page_number ?? null,
        paragraph_index: anc?.paragraph_index ?? null,
        bbox: ann.bbox ?? anc?.bbox ?? null,
        section_name: anc?.section_name ?? null,
        matching_method: ann.match_method,
      };
    });
  }

  // Fallback before artifact generation: display persisted anchors + Phase 3 metadata
  return anchors.map((anc) => {
    const p3 = phase3Map.get(anc.finding_id);
    const hasSpan = anc.matching_method === "EXACT" || anc.matching_method === "FUZZY";
    return {
      finding_id: anc.finding_id,
      title: p3?.short_description ?? anc.finding_id,
      analysis_module: anc.analysis_module,
      severity: anc.severity,
      finding_status: p3?.status ?? anc.issue_category,
      explanation: p3?.detailed_explanation ?? anc.explanation,
      evidence: p3?.evidence?.slice(0, 2).join("; ") ?? anc.exact_excerpt ?? null,
      suggested_action: p3?.suggested_action ?? null,
      annotation_status: hasSpan ? "PENDING_ARTIFACT" : "SKIPPED_UNANCHORED",
      skip_reason: hasSpan ? null : anc.explanation,
      comment_text: null,
      exact_excerpt: anc.exact_excerpt,
      page_number: anc.page_number,
      paragraph_index: anc.paragraph_index,
      bbox: anc.bbox,
      section_name: anc.section_name,
      matching_method: anc.matching_method,
    };
  });
}

export function FindingsReviewPanel({
  findings,
  selectedFindingId,
  onSelectFinding,
  moduleFilter,
  onModuleFilterChange,
  severityFilter,
  onSeverityFilterChange,
  statusFilter,
  onStatusFilterChange,
}: FindingsReviewPanelProps) {
  const modules = Array.from(new Set(findings.map((f) => f.analysis_module))).sort();
  const filtered = findings.filter((f) => {
    if (moduleFilter && f.analysis_module !== moduleFilter) return false;
    if (severityFilter && f.severity.toLowerCase() !== severityFilter) return false;
    if (statusFilter === "applied" && f.annotation_status !== "APPLIED") return false;
    if (statusFilter === "skipped" && f.annotation_status === "APPLIED") return false;
    return true;
  });

  const skippedItems = findings.filter(
    (f) => f.annotation_status !== "APPLIED" && f.annotation_status !== "PENDING_ARTIFACT",
  );
  const selected = findings.find((f) => f.finding_id === selectedFindingId) ?? null;

  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="grid grid-cols-1 gap-2 rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-3 sm:grid-cols-3">
        <div>
          <label htmlFor="review-module-filter" className="block text-[11px] font-medium text-[#526275]">
            Module
          </label>
          <select
            id="review-module-filter"
            value={moduleFilter}
            onChange={(e) => onModuleFilterChange(e.target.value)}
            className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-2 py-1 text-xs text-[#293B50]"
          >
            <option value="">All modules</option>
            {modules.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="review-severity-filter" className="block text-[11px] font-medium text-[#526275]">
            Severity
          </label>
          <select
            id="review-severity-filter"
            value={severityFilter}
            onChange={(e) => onSeverityFilterChange(e.target.value)}
            className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-2 py-1 text-xs text-[#293B50]"
          >
            <option value="">All severities</option>
            <option value="high">high</option>
            <option value="medium">medium</option>
            <option value="low">low</option>
            <option value="info">info</option>
          </select>
        </div>

        <div>
          <label htmlFor="review-status-filter" className="block text-[11px] font-medium text-[#526275]">
            Annotation Status
          </label>
          <select
            id="review-status-filter"
            value={statusFilter}
            onChange={(e) => onStatusFilterChange(e.target.value as "all" | "applied" | "skipped")}
            className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-2 py-1 text-xs text-[#293B50]"
          >
            <option value="all">All ({findings.length})</option>
            <option value="applied">
              Applied ({findings.filter((f) => f.annotation_status === "APPLIED").length})
            </option>
            <option value="skipped">Skipped ({skippedItems.length})</option>
          </select>
        </div>
      </div>

      {/* Selected finding reviewer comment card */}
      {selected ? (
        <div
          className="rounded-md border border-[#293B50]/30 bg-[#F5F1EB] p-4 text-xs"
          data-testid="selected-finding-detail"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono font-semibold text-[#293B50]">{selected.finding_id}</span>
            <span className="rounded border border-[#D6CEC2] bg-white px-2 py-0.5 font-mono text-[10px] text-[#526275]">
              {selected.annotation_status}
            </span>
          </div>
          <p className="mt-1.5 text-sm font-medium text-[#293B50]">{selected.title}</p>
          {selected.comment_text ? (
            <div className="mt-2 rounded border border-[#E4DDD3] bg-[#FCFBF8] p-2.5 text-[#293B50]">
              <div className="mb-1 flex items-center gap-1 font-semibold text-[#526275]">
                <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
                Reviewer Comment
              </div>
              <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed">
                {selected.comment_text}
              </pre>
            </div>
          ) : (
            <p className="mt-2 text-[#526275]">{selected.explanation}</p>
          )}
          {selected.suggested_action ? (
            <p className="mt-2 text-[#1E4D3B]">
              <strong>Suggested Correction:</strong> {selected.suggested_action}
            </p>
          ) : null}
          {selected.skip_reason ? (
            <p className="mt-2 text-[#92400E]">
              <strong>Not Annotated:</strong> {selected.skip_reason}
            </p>
          ) : null}
        </div>
      ) : null}

      {/* Findings list */}
      <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
        {filtered.length === 0 ? (
          <p className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4 text-xs text-[#526275]">
            No findings match the current filter criteria.
          </p>
        ) : (
          filtered.map((item) => {
            const isSelected = selectedFindingId === item.finding_id;
            const isApplied = item.annotation_status === "APPLIED";
            const sevCls = SEVERITY_BADGE[item.severity.toLowerCase()] ?? SEVERITY_BADGE.info;
            const locLabel = item.page_number
              ? `Page ${item.page_number}`
              : item.paragraph_index !== null
                ? `Paragraph ${item.paragraph_index}`
                : item.section_name
                  ? `Section: ${item.section_name}`
                  : "Report-only (no text span)";

            return (
              <button
                key={item.finding_id}
                type="button"
                onClick={() => onSelectFinding(item)}
                data-testid={`finding-card-${item.finding_id}`}
                className={`w-full rounded-md border p-3 text-left transition ${
                  isSelected
                    ? "border-[#293B50] bg-[#FCFBF8] ring-1 ring-[#293B50]"
                    : "border-[#E4DDD3] bg-[#FCFBF8] hover:border-[#B8CDE0]"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <span className="font-mono text-[11px] font-semibold text-[#293B50]">
                    {item.analysis_module} · {item.finding_id}
                  </span>
                  <div className="flex items-center gap-1.5">
                    <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${sevCls}`}>
                      {item.severity}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium ${
                        isApplied
                          ? "bg-[#E6F0EC] text-[#1E4D3B]"
                          : "bg-[#FEF3C7] text-[#92400E]"
                      }`}
                    >
                      {isApplied ? (
                        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                      ) : (
                        <AlertCircle className="h-3 w-3" aria-hidden="true" />
                      )}
                      {item.annotation_status}
                    </span>
                  </div>
                </div>
                <p className="mt-1 text-xs font-medium text-[#293B50]">{item.title}</p>
                <p className="mt-1 line-clamp-2 text-[11px] text-[#526275]">{item.explanation}</p>
                <div className="mt-2 flex items-center gap-1 text-[11px] text-[#526275]">
                  <MapPin className="h-3 w-3 shrink-0" aria-hidden="true" />
                  <span>{locLabel}</span>
                </div>
              </button>
            );
          })
        )}
      </div>

      {/* Separate Skipped Findings & Reasons section */}
      {skippedItems.length > 0 ? (
        <section
          aria-labelledby="skipped-findings-heading"
          className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-4"
        >
          <h3 id="skipped-findings-heading" className="font-serif text-sm font-semibold text-[#293B50]">
            Skipped / Report-Only Findings ({skippedItems.length})
          </h3>
          <ul className="mt-2 divide-y divide-[#E4DDD3] text-xs">
            {skippedItems.map((sk) => (
              <li key={sk.finding_id} className="py-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-[#293B50]">{sk.finding_id}</span>
                  <span className="rounded bg-[#FEF3C7] px-1.5 py-0.5 text-[10px] font-medium text-[#92400E]">
                    {sk.annotation_status}
                  </span>
                </div>
                <p className="mt-1 text-[#526275]">
                  {sk.skip_reason ?? "No reliable span location available for inline highlighting."}
                </p>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
