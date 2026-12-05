import type { ModuleSummary } from "../types/system";

interface ModuleCardProps {
  module: ModuleSummary;
  index: number;
}

const STATUS_BADGE_STYLES: Record<ModuleSummary["status"], string> = {
  planned: "bg-slate-100 text-slate-700 border-slate-200",
  in_progress: "bg-amber-50 text-amber-800 border-amber-200",
  implemented: "bg-emerald-50 text-emerald-800 border-emerald-200",
};

const STATUS_LABELS: Record<ModuleSummary["status"], string> = {
  planned: "Planned (Phase 2–5)",
  in_progress: "In Progress",
  implemented: "Implemented",
};

export function ModuleCard({ module, index }: ModuleCardProps) {
  return (
    <article className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <div>
        <div className="flex items-start justify-between gap-3">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Module {index + 1}
          </span>
          <span
            className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
              STATUS_BADGE_STYLES[module.status]
            }`}
          >
            {STATUS_LABELS[module.status]}
          </span>
        </div>
        <h3 className="mt-2 text-base font-semibold text-slate-900">{module.name}</h3>
        <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{module.description}</p>
      </div>
      <p className="mt-4 border-t border-slate-100 pt-3 font-mono text-xs text-slate-400">
        {module.package}
      </p>
    </article>
  );
}
