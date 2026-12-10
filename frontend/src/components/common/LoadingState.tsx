import { Loader2 } from "lucide-react";

interface LoadingStateProps {
  message?: string;
}

export function LoadingState({ message = "Loading data..." }: LoadingStateProps) {
  return (
    <div
      aria-live="polite"
      className="flex items-center gap-2.5 rounded-md border border-[#E4DDD3] bg-[#FCFBF8] px-4 py-3 text-sm text-[#526275]"
    >
      <Loader2 className="h-4 w-4 animate-spin text-[#293B50]" aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}
