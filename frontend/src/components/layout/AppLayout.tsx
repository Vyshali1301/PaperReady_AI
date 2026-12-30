import { useState } from "react";
import {
  BookOpen,
  ClipboardCheck,
  FileText,
  GitCompare,
  Globe,
  History,
  LayoutDashboard,
  Menu,
  RefreshCw,
  X,
} from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { useSystemStatus } from "../../hooks/useSystemStatus";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/workflow", label: "Start Review", icon: ClipboardCheck, end: true },
  { to: "/papers", label: "My Papers", icon: FileText, end: false },
  { to: "/conferences", label: "Conferences", icon: Globe, end: false },
  { to: "/assessments/new", label: "Run Assessment", icon: ClipboardCheck, end: true },
  { to: "/assessments", label: "History & Results", icon: History, end: true },
  { to: "/assessments/compare", label: "Compare", icon: GitCompare, end: true },
];

export function AppLayout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const {
    data: sysData,
    loading: sysLoading,
    error: sysError,
    refresh: refreshSystemStatus,
  } = useSystemStatus();

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
      isActive
        ? "bg-[#DCE5F2] text-[#293B50]"
        : "text-[#526275] hover:bg-[#EAE4DA] hover:text-[#293B50]"
    }`;

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="flex items-center gap-2.5 border-b border-[#E4DDD3] px-4 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded border border-[#BFD0E8] bg-[#DCE5F2] text-[#293B50]">
            <BookOpen className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <p className="font-serif text-base font-semibold leading-tight text-[#293B50]">
              PaperReady AI
            </p>
            <p className="text-[11px] text-[#526275]">Pre-Submission Intelligence</p>
          </div>
        </div>

        <nav aria-label="Primary Navigation" className="space-y-1 px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setMobileOpen(false)}
                className={navLinkClass}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-[#E4DDD3] p-4 text-xs text-[#526275]">
        {sysLoading && !sysData && !sysError ? (
          <div className="flex items-center justify-between gap-2">
            <span>PostgreSQL: Checking / Unknown</span>
            <span className="inline-block h-2 w-2 rounded-full bg-[#526275]" aria-hidden="true" />
          </div>
        ) : sysError || !sysData ? (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium text-[#991B1B]">PostgreSQL: Disconnected</span>
              <button
                type="button"
                aria-label="Refresh system status"
                onClick={refreshSystemStatus}
                className="rounded p-1 text-[#526275] hover:bg-[#EAE4DA] hover:text-[#293B50]"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
            <p className="text-[11px] text-[#526275]">Backend unreachable</p>
          </div>
        ) : (
          <div className="space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-medium text-[#293B50]">API {sysData.version}</span>
              <div className="flex items-center gap-1.5">
                <span
                  className={`inline-block h-2 w-2 rounded-full ${
                    sysData.database_connected ? "bg-[#1E4D3B]" : "bg-[#991B1B]"
                  }`}
                  aria-hidden="true"
                />
                <button
                  type="button"
                  aria-label="Refresh system status"
                  onClick={refreshSystemStatus}
                  className="rounded p-0.5 text-[#526275] hover:bg-[#EAE4DA] hover:text-[#293B50]"
                >
                  <RefreshCw className="h-3 w-3" aria-hidden="true" />
                </button>
              </div>
            </div>
            <p>
              PostgreSQL:{" "}
              <span
                className={`font-medium ${
                  sysData.database_connected ? "text-[#1E4D3B]" : "text-[#991B1B]"
                }`}
              >
                {sysData.database_connected ? "Connected" : "Disconnected"}
              </span>
            </p>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F5F1EB] text-[#293B50]">
      {/* Mobile Header */}
      <header className="no-print flex items-center justify-between border-b border-[#E4DDD3] bg-[#FCFBF8] px-4 py-3 lg:hidden">
        <div className="flex items-center gap-2">
          <BookOpen className="h-5 w-5 text-[#293B50]" aria-hidden="true" />
          <span className="font-serif text-base font-semibold text-[#293B50]">
            PaperReady AI
          </span>
        </div>
        <button
          type="button"
          aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen((o) => !o)}
          className="rounded border border-[#D6CEC2] bg-white p-1.5 text-[#293B50]"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      {/* Mobile Drawer */}
      {mobileOpen ? (
        <div className="no-print border-b border-[#E4DDD3] bg-[#FCFBF8] lg:hidden">
          {sidebarContent}
        </div>
      ) : null}

      <div className="mx-auto flex max-w-[1440px]">
        {/* Desktop Sidebar */}
        <aside className="no-print hidden w-64 shrink-0 border-r border-[#E4DDD3] bg-[#FCFBF8] lg:block lg:min-h-screen">
          {sidebarContent}
        </aside>

        {/* Main Content */}
        <main className="min-w-0 flex-1 px-4 py-6 sm:px-8 lg:py-8">
          <div className="mx-auto max-w-5xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
