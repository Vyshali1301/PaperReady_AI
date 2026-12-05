import { BookOpenCheck } from "lucide-react";

interface NavbarProps {
  activeTab: "overview" | "architecture";
  onSelectTab: (tab: "overview" | "architecture") => void;
}

export function Navbar({ activeTab, onSelectTab }: NavbarProps) {
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-white">
            <BookOpenCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <span className="text-base font-semibold tracking-tight text-slate-900">
              PaperReady AI
            </span>
            <p className="text-xs text-slate-500">
              Pre-Submission Research Paper Intelligence
            </p>
          </div>
        </div>

        <nav aria-label="Primary Navigation" className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onSelectTab("overview")}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
              activeTab === "overview"
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            Overview
          </button>
          <button
            type="button"
            onClick={() => onSelectTab("architecture")}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
              activeTab === "architecture"
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            Architecture & Scope
          </button>
        </nav>
      </div>
    </header>
  );
}
