import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { ConfirmModal } from "../components/common/ConfirmModal";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { useAsync } from "../hooks/useAsync";
import { conferenceService } from "../services/conferenceService";
import type { ConferenceResponse } from "../types/conference";

export function ConferencesPage() {
  const [skip, setSkip] = useState(0);
  const limit = 20;
  const confs = useAsync((signal) => conferenceService.list(skip, limit, signal), [skip]);

  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [acronym, setAcronym] = useState("");
  const [officialUrl, setOfficialUrl] = useState("");
  const [year, setYear] = useState("2026");
  const [editionLabel, setEditionLabel] = useState("2026");
  const [location, setLocation] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);

  const [deleteTarget, setDeleteTarget] = useState<ConferenceResponse | null>(null);
  const [deleting, setDeleting] = useState(false);

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setActionError(null);
    try {
      await conferenceService.create({
        name: name.trim(),
        official_url: officialUrl.trim(),
        acronym: acronym.trim() || null,
        year: year ? Number(year) : null,
        edition_label: editionLabel.trim(),
        location: location.trim() || null,
      });
      setName("");
      setAcronym("");
      setOfficialUrl("");
      setLocation("");
      setShowForm(false);
      setSkip(0);
      confs.refresh();
    } catch (err) {
      setActionError(err);
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setActionError(null);
    try {
      await conferenceService.delete(deleteTarget.id);
      setDeleteTarget(null);
      confs.refresh();
    } catch (err) {
      setActionError(err);
    } finally {
      setDeleting(false);
    }
  };

  const columns: DataColumn<ConferenceResponse>[] = [
    {
      key: "name",
      header: "Conference",
      render: (c) => (
        <div>
          <Link to={`/conferences/${c.id}`} className="font-medium text-[#293B50] hover:underline">
            {c.name}
            {c.acronym ? ` (${c.acronym})` : ""}
          </Link>
          <p className="truncate text-xs text-[#526275]">{c.official_url}</p>
        </div>
      ),
    },
    {
      key: "editions",
      header: "Editions",
      render: (c) => (
        <span className="rounded bg-[#DCE5F2] px-2 py-0.5 text-xs font-medium text-[#233B59]">
          {c.editions.length} edition(s)
        </span>
      ),
    },
    {
      key: "updated",
      header: "Updated",
      render: (c) => (
        <span className="text-xs text-[#526275]">{new Date(c.updated_at).toLocaleDateString()}</span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (c) => (
        <div className="flex items-center gap-3">
          <Link
            to={`/conferences/${c.id}`}
            className="text-xs font-medium text-[#233B59] hover:underline"
          >
            Inspect & Extract
          </Link>
          <button
            type="button"
            aria-label={`Delete ${c.name}`}
            onClick={() => setDeleteTarget(c)}
            className="inline-flex items-center gap-1 text-xs font-medium text-[#991B1B] hover:underline"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            Delete
          </button>
        </div>
      ),
    },
  ];

  const total = confs.data?.total ?? 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Conference Intelligence"
        subtitle="Register official conference websites, manage editions, and extract evidence-backed submission requirements."
        actions={
          <button
            type="button"
            onClick={() => setShowForm((s) => !s)}
            className="inline-flex items-center gap-1.5 rounded bg-[#293B50] px-3.5 py-1.5 text-sm font-medium text-white hover:bg-[#1E2C3C]"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            {showForm ? "Close Form" : "Register Conference"}
          </button>
        }
      />

      {actionError ? <ErrorAlert error={actionError} title="Conference Error" /> : null}

      {showForm ? (
        <form
          onSubmit={handleRegister}
          className="space-y-4 rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-5"
        >
          <h2 className="font-serif text-base font-semibold text-[#293B50]">
            Register Official Conference
          </h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="conf-name" className="block text-xs font-medium text-[#293B50]">
                Conference Name *
              </label>
              <input
                id="conf-name"
                required
                minLength={2}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="International Conference on Machine Learning"
                className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="conf-acronym" className="block text-xs font-medium text-[#293B50]">
                Acronym
              </label>
              <input
                id="conf-acronym"
                value={acronym}
                onChange={(e) => setAcronym(e.target.value)}
                placeholder="ICML"
                className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-1.5 text-sm"
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="conf-url" className="block text-xs font-medium text-[#293B50]">
                Official CFP / Guidelines URL *
              </label>
              <input
                id="conf-url"
                type="url"
                required
                value={officialUrl}
                onChange={(e) => setOfficialUrl(e.target.value)}
                placeholder="https://example.org/cfp"
                className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="conf-year" className="block text-xs font-medium text-[#293B50]">
                Edition Year
              </label>
              <input
                id="conf-year"
                type="number"
                min={1950}
                max={2100}
                value={year}
                onChange={(e) => setYear(e.target.value)}
                className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="conf-label" className="block text-xs font-medium text-[#293B50]">
                Edition Label
              </label>
              <input
                id="conf-label"
                value={editionLabel}
                onChange={(e) => setEditionLabel(e.target.value)}
                placeholder="2026"
                className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-1.5 text-sm"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded border border-[#D6CEC2] bg-white px-3 py-1.5 text-sm text-[#293B50]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded bg-[#293B50] px-4 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              {submitting ? "Registering..." : "Save Conference"}
            </button>
          </div>
        </form>
      ) : null}

      {confs.loading ? (
        <LoadingState message="Loading registered conferences..." />
      ) : confs.error ? (
        <ErrorAlert error={confs.error} onRetry={confs.refresh} />
      ) : !confs.data || confs.data.items.length === 0 ? (
        <EmptyState
          title="No conferences registered"
          description="Register a conference with its official public CFP or guidelines URL to extract requirements."
        />
      ) : (
        <div className="space-y-3">
          <DataTable
            columns={columns}
            rows={confs.data.items}
            rowKey={(c) => c.id}
            caption="Registered academic conferences"
          />
          <div className="flex items-center justify-between text-xs text-[#526275]">
            <span>
              Showing {skip + 1}–{Math.min(skip + confs.data.items.length, total)} of {total}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={skip === 0}
                onClick={() => setSkip((s) => Math.max(0, s - limit))}
                className="rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={skip + limit >= total}
                onClick={() => setSkip((s) => s + limit)}
                className="rounded border border-[#D6CEC2] bg-[#FCFBF8] px-3 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Delete Conference"
        description={
          deleteTarget
            ? `Delete "${deleteTarget.name}" and all associated editions, extraction runs, requirements, and evidence?`
            : ""
        }
        confirmLabel="Delete Conference"
        busy={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
      />
    </div>
  );
}
