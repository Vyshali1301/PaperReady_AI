import { Database, RefreshCw, Server } from "lucide-react";
import type { SystemStatusResponse } from "../types/system";

interface BackendStatusBannerProps {
  data: SystemStatusResponse | null;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
}

export function BackendStatusBanner({
  data,
  loading,
  error,
  onRefresh,
}: BackendStatusBannerProps) {
  return (
    <section
      aria-label="System Connectivity Status"
      className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="grid gap-3 sm:grid-cols-2 sm:gap-6">
          <div className="flex items-center gap-3">
            <Server className="h-5 w-5 text-slate-500" aria-hidden="true" />
            <div>
              <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                FastAPI Backend
              </p>
              {loading ? (
                <p className="text-sm font-medium text-slate-600">Checking connection...</p>
              ) : error ? (
                <p className="text-sm font-medium text-amber-700">
                  Not reachable ({error})
                </p>
              ) : (
                <p className="text-sm font-medium text-emerald-700">
                  Connected ({data?.version})
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Database className="h-5 w-5 text-slate-500" aria-hidden="true" />
            <div>
              <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                PostgreSQL Database
              </p>
              {loading ? (
                <p className="text-sm font-medium text-slate-600">Checking...</p>
              ) : error ? (
                <p className="text-sm font-medium text-slate-500">Unknown (API offline)</p>
              ) : data?.database_connected ? (
                <p className="text-sm font-medium text-emerald-700">Connected</p>
              ) : (
                <p className="text-sm font-medium text-amber-700">
                  {data?.database_status ?? "Not connected"}
                </p>
              )}
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 sm:self-center"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
          Refresh Status
        </button>
      </div>
    </section>
  );
}
