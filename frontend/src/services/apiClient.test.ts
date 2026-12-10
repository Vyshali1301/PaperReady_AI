import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiDelete, apiGet, apiPatch, apiPost, apiUpload } from "./apiClient";

describe("apiClient", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("parses JSON responses for GET, POST, PATCH, DELETE, and upload", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ ok: true }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiGet<{ ok: boolean }>("/api/v1/documents")).resolves.toEqual({ ok: true });
    await expect(apiPost<{ ok: boolean }>("/api/v1/conferences", { name: "ICML" })).resolves.toEqual({ ok: true });
    await expect(apiPatch<{ ok: boolean }>("/api/v1/conferences/1", { name: "ICML 2" })).resolves.toEqual({ ok: true });
    await expect(apiDelete<{ ok: boolean }>("/api/v1/documents/1")).resolves.toEqual({ ok: true });

    const fd = new FormData();
    fd.append("file", new Blob(["abc"]), "paper.docx");
    await expect(apiUpload<{ ok: boolean }>("/api/v1/documents/upload", fd)).resolves.toEqual({ ok: true });

    expect(fetchMock).toHaveBeenCalledTimes(5);
  });

  it("retries transient GET network failures and recovers", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ recovered: true }),
      });
    vi.stubGlobal("fetch", fetchMock);

    const res = await apiGet<{ recovered: boolean }>("/api/v1/documents", undefined, {
      maxRetries: 2,
      retryDelaysMs: [5, 5],
    });
    expect(res).toEqual({ recovered: true });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("throws a clear friendly ApiError when GET retries are exhausted", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      apiGet("/api/v1/documents", undefined, { maxRetries: 2, retryDelaysMs: [5, 5] }),
    ).rejects.toMatchObject({
      name: "ApiError",
      status: 0,
      code: "network_unavailable",
    });
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("does not retry HTTP 4xx validation/client errors", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      headers: { get: () => "application/json" },
      json: async () => ({
        error: { code: "validation_error", message: "Invalid UUID." },
      }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      apiGet("/api/v1/documents/bad-id", undefined, { maxRetries: 2, retryDelaysMs: [5, 5] }),
    ).rejects.toMatchObject({
      name: "ApiError",
      status: 422,
      code: "validation_error",
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("never automatically retries destructive DELETE or POST operations", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiDelete("/api/v1/documents/1")).rejects.toThrow(TypeError);
    await expect(apiPost("/api/v1/documents/1/analyze")).rejects.toThrow(TypeError);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("parses FastAPI AppError envelope into ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        headers: { get: () => "application/json" },
        json: async () => ({
          error: {
            code: "assessment_in_progress",
            message: "A compliance assessment is already in progress.",
          },
        }),
      }),
    );

    await expect(apiPost("/api/v1/compliance/assessments", {})).rejects.toMatchObject({
      name: "ApiError",
      status: 409,
      code: "assessment_in_progress",
      message: "A compliance assessment is already in progress.",
    });
  });

  it("falls back safely when error body is not JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 502,
        headers: { get: () => "text/plain" },
      }),
    );

    try {
      await apiGet("/health", undefined, { maxRetries: 0 });
      expect.unreachable();
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
      expect((err as ApiError).status).toBe(502);
      expect((err as ApiError).message).toBe("Request failed with status 502");
    }
  });
});
