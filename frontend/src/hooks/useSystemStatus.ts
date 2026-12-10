import { useCallback, useEffect, useRef, useState } from "react";
import { systemService } from "../services/systemService";
import type { SystemStatusResponse } from "../types/system";

const DEFAULT_RECOVERY_POLL_MS = 10000;

export interface UseSystemStatusOptions {
  pollIntervalMs?: number;
}

export interface UseSystemStatusResult {
  data: SystemStatusResponse | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

export function useSystemStatus(
  options?: UseSystemStatusOptions,
): UseSystemStatusResult {
  const pollIntervalMs = options?.pollIntervalMs ?? DEFAULT_RECOVERY_POLL_MS;
  const [data, setData] = useState<SystemStatusResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const inFlightRef = useRef(false);
  const mountedRef = useRef(true);
  const activeControllerRef = useRef<AbortController | null>(null);

  const fetchStatus = useCallback(async () => {
    if (inFlightRef.current) {
      return;
    }
    inFlightRef.current = true;
    const controller = new AbortController();
    activeControllerRef.current = controller;

    if (mountedRef.current) {
      setLoading(true);
    }

    try {
      const result = await systemService.getSystemStatus(controller.signal);
      if (!mountedRef.current || controller.signal.aborted) {
        return;
      }
      setData(result);
      setError(null);
    } catch (err) {
      if (
        !mountedRef.current ||
        controller.signal.aborted ||
        (err instanceof DOMException && err.name === "AbortError")
      ) {
        return;
      }
      setData(null);
      setError(
        err instanceof Error
          ? err.message
          : "Unable to reach the PaperReady AI backend API.",
      );
    } finally {
      inFlightRef.current = false;
      if (activeControllerRef.current === controller) {
        activeControllerRef.current = null;
      }
      if (mountedRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    void fetchStatus();

    const handleFocus = () => {
      void fetchStatus();
    };
    const handleVisibility = () => {
      if (document.visibilityState === "visible") {
        void fetchStatus();
      }
    };

    window.addEventListener("focus", handleFocus);
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      mountedRef.current = false;
      activeControllerRef.current?.abort();
      window.removeEventListener("focus", handleFocus);
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [fetchStatus]);

  // Poll only while disconnected or backend reports PostgreSQL not connected
  useEffect(() => {
    const needsRecovery = Boolean(error) || (data !== null && !data.database_connected);
    if (!needsRecovery) {
      return;
    }
    const timer = window.setInterval(() => {
      void fetchStatus();
    }, pollIntervalMs);
    return () => window.clearInterval(timer);
  }, [error, data, pollIntervalMs, fetchStatus]);

  const refresh = useCallback(() => {
    void fetchStatus();
  }, [fetchStatus]);

  return {
    data,
    loading,
    error,
    refresh,
  };
}
