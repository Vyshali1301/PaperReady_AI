import { FileText, Globe, Info } from "lucide-react";
import { BackendStatusBanner } from "../components/BackendStatusBanner";
import { ModuleCard } from "../components/ModuleCard";
import { useSystemStatus } from "../hooks/useSystemStatus";
import type { ModuleSummary } from "../types/system";

const FALLBACK_MODULES: ModuleSummary[] = [
  {
    id: "document_formatting",
    name: "Document and Formatting Analysis",
    package: "app.modules.document / app.modules.formatting",
    status: "planned",
    description: "DOCX parsing, margins, fonts, spacing, page count, and anonymization checks.",
  },
  {
    id: "figures_tables",
    name: "Figure and Table Cross-reference Analysis",
    package: "app.modules.figures_tables",
    status: "planned",
    description: "Figure/table numbering continuity, captions, and in-text callout verification.",
  },
  {
    id: "citations",
    name: "Citation and Reference Verification",
    package: "app.modules.citations",
    status: "planned",
    description: "In-text citation to bibliography mapping and reference formatting checks.",
  },
  {
    id: "structure",
    name: "Paper Structure Analysis",
    package: "app.modules.structure",
    status: "planned",
    description: "Detection and logical ordering of standard academic sections.",
  },
  {
    id: "ai_writing",
    name: "AI-Writing Risk Analysis",
    package: "app.modules.ai_writing",
    status: "planned",
    description: "Transparent linguistic risk indicators without fabricated certainty claims.",
  },
  {
    id: "image_analysis",
    name: "Figure and Image Intelligence",
    package: "app.modules.image_analysis",
    status: "planned",
    description: "Embedded image DPI, resolution, legibility, and caption alignment.",
  },
  {
    id: "conference",
    name: "Conference Requirement Intelligence",
    package: "app.modules.conference",
    status: "planned",
    description: "Extraction of verifiable submission rules from official CFP/guidelines URLs.",
  },
  {
    id: "recommendations",
    name: "Publication Readiness and Recommendation Engine",
    package: "app.modules.compliance / app.modules.recommendations",
    status: "planned",
    description: "Evidence-based compliance comparison and prioritized improvement guidance.",
  },
];

interface DashboardPageProps {
  activeTab: "overview" | "architecture";
}

export function DashboardPage({ activeTab }: DashboardPageProps) {
  const { data, loading, error, refresh } = useSystemStatus();
  const modules = data?.modules ?? FALLBACK_MODULES;

  return (
    <main className="mx-auto max-w-6xl space-y-8 px-4 py-8 sm:px-6">
      {/* Phase 1 Status Notice */}
      <div className="rounded-lg border border-sky-200 bg-sky-50 p-4 text-sky-950">
        <div className="flex items-start gap-3">
          <Info className="mt-0.5 h-5 w-5 shrink-0 text-sky-700" aria-hidden="true" />
          <div className="text-sm">
            <p className="font-semibold">
              Phase 1: Project Foundation &amp; Architecture
            </p>
            <p className="mt-1 text-sky-900">
              Manuscript upload, conference CFP extraction, and automated analysis modules are
              under development and will be implemented in Phases 2–5. No simulated or fabricated
              analysis results are displayed.
            </p>
          </div>
        </div>
      </div>

      {/* Live Backend & Database Status */}
      <BackendStatusBanner
        data={data}
        loading={loading}
        error={error}
        onRefresh={refresh}
      />

      {activeTab === "overview" ? (
        <>
          {/* Planned Input Workflow Preview (Disabled until Phase 2/6) */}
          <section aria-labelledby="workflow-heading" className="space-y-4">
            <div>
              <h1 id="workflow-heading" className="text-xl font-semibold text-slate-900">
                Pre-Submission Evaluation Workspace
              </h1>
              <p className="mt-1 text-sm text-slate-600">
                PaperReady AI will evaluate DOCX manuscripts against official conference
                guidelines and report verifiable findings (PASS, WARNING, ISSUE, UNKNOWN).
              </p>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded-lg border border-dashed border-slate-300 bg-white p-6">
                <div className="flex items-center gap-3 text-slate-700">
                  <FileText className="h-5 w-5 text-slate-500" aria-hidden="true" />
                  <h2 className="text-sm font-semibold">1. Research Manuscript (DOCX)</h2>
                </div>
                <p className="mt-2 text-sm text-slate-500">
                  Secure DOCX upload and canonical document parsing will be enabled in Phase 2.
                </p>
                <button
                  type="button"
                  disabled
                  className="mt-4 cursor-not-allowed rounded-md border border-slate-200 bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-500"
                >
                  Upload Available in Phase 2
                </button>
              </div>

              <div className="rounded-lg border border-dashed border-slate-300 bg-white p-6">
                <div className="flex items-center gap-3 text-slate-700">
                  <Globe className="h-5 w-5 text-slate-500" aria-hidden="true" />
                  <h2 className="text-sm font-semibold">
                    2. Official Conference / CFP URL
                  </h2>
                </div>
                <p className="mt-2 text-sm text-slate-500">
                  Conference requirement extraction and rule provenance will be enabled in Phase 4.
                </p>
                <button
                  type="button"
                  disabled
                  className="mt-4 cursor-not-allowed rounded-md border border-slate-200 bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-500"
                >
                  URL Extraction Available in Phase 4
                </button>
              </div>
            </div>
          </section>

          {/* Eight-Module Scope */}
          <section aria-labelledby="modules-heading" className="space-y-4">
            <div>
              <h2 id="modules-heading" className="text-lg font-semibold text-slate-900">
                Eight-Module Analysis Scope
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Each module is isolated within the modular monolithic backend so it can be
                developed, tested, and evaluated independently.
              </p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {modules.map((mod, idx) => (
                <ModuleCard key={mod.id} module={mod} index={idx} />
              ))}
            </div>
          </section>
        </>
      ) : (
        <section
          aria-labelledby="architecture-heading"
          className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm"
        >
          <h1 id="architecture-heading" className="text-xl font-semibold text-slate-900">
            Modular Monolithic Architecture
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            PaperReady AI separates presentation, API routing, orchestration services, independent
            analysis modules, and PostgreSQL persistence without unnecessary microservices:
          </p>
          <div className="mt-4 overflow-x-auto rounded-md bg-slate-900 p-4 font-mono text-xs text-slate-100">
            Frontend (React + TypeScript) → FastAPI API (/api/v1) → Backend Services → Analysis
            Modules → PostgreSQL &amp; File Storage → Evidence-Based Reports
          </div>
          <div className="mt-6 grid gap-4 sm:grid-cols-3">
            <div className="rounded-md border border-slate-200 p-4">
              <h2 className="text-sm font-semibold text-slate-900">Frontend Layer</h2>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                React, TypeScript, Vite, and Tailwind CSS with typed API services and hooks.
              </p>
            </div>
            <div className="rounded-md border border-slate-200 p-4">
              <h2 className="text-sm font-semibold text-slate-900">Backend Layer</h2>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                FastAPI, Pydantic validation, structured logging, and isolated domain packages.
              </p>
            </div>
            <div className="rounded-md border border-slate-200 p-4">
              <h2 className="text-sm font-semibold text-slate-900">Persistence Layer</h2>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                PostgreSQL with SQLAlchemy 2.x, Alembic migrations, and structured local file
                storage.
              </p>
            </div>
          </div>
        </section>
      )}
    </main>
  );
}
