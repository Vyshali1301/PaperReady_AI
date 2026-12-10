import { useState } from "react";
import { Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { ConfirmModal } from "../components/common/ConfirmModal";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { StatusBadge } from "../components/common/StatusBadge";
import { DocxUploadDropzone } from "../components/documents/DocxUploadDropzone";
import { useAsync } from "../hooks/useAsync";
import { documentService } from "../services/documentService";
import type { DocumentSummaryResponse } from "../types/document";

export function PapersPage() {
  const [skip, setSkip] = useState(0);
  const limit = 20;
  const docs = useAsync((signal) => documentService.list(skip, limit, signal), [skip]);

  const [uploading, setUploading] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [deleteTarget, setDeleteTarget] = useState<DocumentSummaryResponse | null>(null);
  const [deleting, setDeleting] = useState(false);

  const handleUpload = async (file: File) => {
    setUploading(true);
    setActionError(null);
    try {
      await documentService.upload(file);
      setSkip(0);
      docs.refresh();
    } catch (err) {
      setActionError(err);
    } finally {
      setUploading(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setActionError(null);
    try {
      await documentService.delete(deleteTarget.id);
      setDeleteTarget(null);
      docs.refresh();
    } catch (err) {
      setActionError(err);
    } finally {
      setDeleting(false);
    }
  };

  const columns: DataColumn<DocumentSummaryResponse>[] = [
    {
      key: "filename",
      header: "Manuscript",
      render: (doc) => (
        <div>
          <Link
            to={`/papers/${doc.id}`}
            className="font-medium text-[#293B50] hover:underline"
          >
            {doc.original_filename}
          </Link>
          <p className="font-mono text-xs text-[#526275]">{doc.id}</p>
        </div>
      ),
    },
    {
      key: "size",
      header: "Size",
      render: (doc) => <span className="text-xs">{(doc.file_size / 1024).toFixed(1)} KB</span>,
    },
    {
      key: "status",
      header: "Processing / Extraction",
      render: (doc) => (
        <div className="space-y-1">
          <div className="flex flex-wrap gap-1.5">
            <StatusBadge status={doc.processing_status} />
            <StatusBadge status={doc.extraction_status} />
          </div>
          {doc.error_message ? (
            <p className="text-xs text-[#991B1B]">{doc.error_message}</p>
          ) : null}
        </div>
      ),
    },
    {
      key: "uploaded",
      header: "Uploaded",
      render: (doc) => (
        <span className="text-xs text-[#526275]">
          {new Date(doc.upload_timestamp).toLocaleString()}
        </span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (doc) => (
        <div className="flex items-center gap-3">
          <Link
            to={`/papers/${doc.id}`}
            className="text-xs font-medium text-[#233B59] hover:underline"
          >
            Inspect & Analyze
          </Link>
          <button
            type="button"
            aria-label={`Delete ${doc.original_filename}`}
            onClick={() => setDeleteTarget(doc)}
            className="inline-flex items-center gap-1 text-xs font-medium text-[#991B1B] hover:underline"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            Delete
          </button>
        </div>
      ),
    },
  ];

  const total = docs.data?.total ?? 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="My Papers"
        subtitle="Upload DOCX research manuscripts, inspect extraction status, and launch Phase 3 analysis."
      />

      <DocxUploadDropzone uploading={uploading} onUpload={handleUpload} />

      {actionError ? <ErrorAlert error={actionError} title="Document Operation Failed" /> : null}

      {docs.loading ? (
        <LoadingState message="Loading uploaded manuscripts..." />
      ) : docs.error ? (
        <ErrorAlert error={docs.error} onRetry={docs.refresh} />
      ) : !docs.data || docs.data.items.length === 0 ? (
        <EmptyState
          title="No manuscripts found"
          description="Use the upload area above to submit your first DOCX manuscript."
        />
      ) : (
        <div className="space-y-3">
          <DataTable
            columns={columns}
            rows={docs.data.items}
            rowKey={(d) => d.id}
            caption="Uploaded research manuscripts"
          />
          <div className="flex items-center justify-between text-xs text-[#526275]">
            <span>
              Showing {skip + 1}–{Math.min(skip + docs.data.items.length, total)} of {total}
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
        title="Delete Manuscript"
        description={
          deleteTarget
            ? `Permanently delete "${deleteTarget.original_filename}" along with its stored file, Phase 3 analyses, and historical compliance assessments?`
            : ""
        }
        confirmLabel="Delete Manuscript"
        busy={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
      />
    </div>
  );
}
