import { useCallback, useEffect, useState } from "react";
import { systemService } from "../services/systemService";
import type { SystemStatusResponse } from "../types/system";

export interface UseSystemStatusResult {
  data: SystemStatusResponse | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

export function useSystemStatus(): UseSystemStatusResult {
  const [data, setData] = useState<SystemStatusResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchStatus = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const result = await systemService.getSystemStatus(signal);
      setData(result);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setData(null);
      setError(
        err instanceof Error
          ? err.message
          : "Unable to reach the PaperReady AI backend API."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void fetchStatus(controller.signal);
    return () => controller.abort();
  }, [fetchStatus]);

  return {
    data,
    loading,
    error,
    refresh: () => {
      void fetchStatus();
    },
  };
}
