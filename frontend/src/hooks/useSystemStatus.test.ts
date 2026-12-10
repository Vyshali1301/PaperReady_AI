import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { systemService } from "../services/systemService";
import { useSystemStatus } from "./useSystemStatus";

vi.mock("../services/systemService");

const CONNECTED_RESPONSE = {
  application: "PaperReady AI",
  version: "0.5.0-phase5",
  phase: "Phase 5",
  database_engine: "postgresql" as const,
  database_connected: true,
  database_status: "connected",
  modules: [],
};

const DISCONNECTED_RESPONSE = {
  ...CONNECTED_RESPONSE,
  database_connected: false,
  database_status: "not_connected",
};

describe("useSystemStatus", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("recovers from initial failure and disconnected state to connected", async () => {
    vi.useFakeTimers();
    vi.mocked(systemService.getSystemStatus)
      .mockRejectedValueOnce(new Error("Backend warming up"))
      .mockResolvedValueOnce(DISCONNECTED_RESPONSE)
      .mockResolvedValueOnce(CONNECTED_RESPONSE);

    const { result } = renderHook(() => useSystemStatus({ pollIntervalMs: 1000 }));

    await act(async () => {
      await Promise.resolve();
    });
    expect(result.current.error).toBe("Backend warming up");
    expect(result.current.data).toBeNull();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(result.current.error).toBeNull();
    expect(result.current.data?.database_connected).toBe(false);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(result.current.error).toBeNull();
    expect(result.current.data?.database_connected).toBe(true);
  });

  it("prevents overlapping status requests", async () => {
    let resolveFirst!: (val: typeof CONNECTED_RESPONSE) => void;
    const pendingPromise = new Promise<typeof CONNECTED_RESPONSE>((resolve) => {
      resolveFirst = resolve;
    });
    vi.mocked(systemService.getSystemStatus).mockReturnValueOnce(pendingPromise);

    const { result } = renderHook(() => useSystemStatus({ pollIntervalMs: 10000 }));

    act(() => {
      result.current.refresh();
      window.dispatchEvent(new Event("focus"));
    });

    expect(systemService.getSystemStatus).toHaveBeenCalledTimes(1);

    await act(async () => {
      resolveFirst(CONNECTED_RESPONSE);
      await pendingPromise;
    });

    expect(result.current.data?.database_connected).toBe(true);
  });

  it("cleans up timers and window/document listeners on unmount", async () => {
    const removeWindowSpy = vi.spyOn(window, "removeEventListener");
    const removeDocSpy = vi.spyOn(document, "removeEventListener");
    const clearIntervalSpy = vi.spyOn(window, "clearInterval");

    vi.mocked(systemService.getSystemStatus).mockRejectedValue(new Error("Offline"));

    const { unmount } = renderHook(() => useSystemStatus({ pollIntervalMs: 5000 }));
    await waitFor(() => expect(systemService.getSystemStatus).toHaveBeenCalledTimes(1));

    unmount();

    expect(removeWindowSpy).toHaveBeenCalledWith("focus", expect.any(Function));
    expect(removeDocSpy).toHaveBeenCalledWith("visibilitychange", expect.any(Function));
    expect(clearIntervalSpy).toHaveBeenCalled();
  });
});
