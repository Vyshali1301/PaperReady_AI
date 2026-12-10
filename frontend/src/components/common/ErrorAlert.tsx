import { AlertCircle, RefreshCw } from "lucide-react";
import { ApiError } from "../../services/apiClient";

interface ErrorAlertProps {
  error: unknown;
  title?: string;
  onRetry?: () => void;
}

export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  if (typeof error === "string") {
    return error;
  }
  return "An unexpected error occurred while communicating with the server.";
}

export function ErrorAlert({ error, title = "Request Error", onRetry }: ErrorAlertProps) {
  if (!error) return null;
  const message = getErrorMessage(error);
  const code = error instanceof ApiError ? error.code : undefined;

  return (
    <div
      role="alert"
      className="rounded-md border border-[#FECACA] bg-[#FEF2F2] p-4 text-[#7F1D1D]"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#991B1B]" aria-hidden="true" />
          <div className="text-sm">
            <p className="font-semibold">
              {title}
              {code ? <span className="ml-2 font-mono text-xs font-normal">({code})</span> : null}
            </p>
            <p className="mt-1">{message}</p>
          </div>
        </div>
        {onRetry ? (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex shrink-0 items-center gap-1.5 rounded border border-[#FECACA] bg-white px-2.5 py-1 text-xs font-medium text-[#7F1D1D] hover:bg-[#FEF2F2]"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </button>
        ) : null}
      </div>
    </div>
  );
}
