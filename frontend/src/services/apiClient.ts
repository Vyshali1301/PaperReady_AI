import type { BackendErrorEnvelope } from "../types/api";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

const DEFAULT_RETRY_DELAYS_MS = [350, 750];

export class ApiError extends Error {
  status: number;
  code?: string;
  details?: unknown;

  constructor(message: string, status: number, code?: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export interface RetryOptions {
  maxRetries?: number;
  retryDelaysMs?: number[];
}

function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

function isTransientFailure(err: unknown): boolean {
  if (isAbortError(err)) return false;
  if (err instanceof ApiError) {
    return err.status === 502 || err.status === 503 || err.status === 504;
  }
  return err instanceof TypeError;
}

function sleepWithSignal(ms: number, signal?: AbortSignal): Promise<void> {
  if (signal?.aborted) {
    return Promise.reject(new DOMException("Aborted", "AbortError"));
  }
  return new Promise((resolve, reject) => {
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };
    const timer = window.setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let message = `Request failed with status ${response.status}`;
  let code: string | undefined;
  let details: unknown;

  try {
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      const payload = (await response.json()) as BackendErrorEnvelope;
      if (payload?.error?.message) {
        message = payload.error.message;
        code = payload.error.code;
        details = payload.error.details;
      } else if (typeof payload?.detail === "string") {
        message = payload.detail;
      }
    }
  } catch {
    // Keep safe fallback message if error body is unreadable
  }

  return new ApiError(message, response.status, code, details);
}

async function requestJson<T>(path: string, init: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, init);
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as T;
}

export async function apiGet<T>(
  path: string,
  signal?: AbortSignal,
  retryOptions?: RetryOptions,
): Promise<T> {
  const maxRetries = retryOptions?.maxRetries ?? DEFAULT_RETRY_DELAYS_MS.length;
  const delays = retryOptions?.retryDelaysMs ?? DEFAULT_RETRY_DELAYS_MS;

  let attempt = 0;
  while (true) {
    try {
      return await requestJson<T>(path, {
        method: "GET",
        headers: { Accept: "application/json" },
        signal,
      });
    } catch (err) {
      if (isAbortError(err) || signal?.aborted) {
        throw err;
      }
      if (attempt < maxRetries && isTransientFailure(err)) {
        const delayMs = delays[attempt] ?? delays[delays.length - 1] ?? 500;
        attempt += 1;
        await sleepWithSignal(delayMs, signal);
        continue;
      }
      if (err instanceof TypeError) {
        throw new ApiError(
          "Unable to reach the PaperReady AI backend API. Please verify the backend server is running and try again.",
          0,
          "network_unavailable",
        );
      }
      throw err;
    }
  }
}

export function apiPost<T>(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const hasBody = body !== undefined;
  return requestJson<T>(path, {
    method: "POST",
    headers: hasBody
      ? { Accept: "application/json", "Content-Type": "application/json" }
      : { Accept: "application/json" },
    body: hasBody ? JSON.stringify(body) : undefined,
    signal,
  });
}

export function apiPatch<T>(
  path: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<T> {
  return requestJson<T>(path, {
    method: "PATCH",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
    signal,
  });
}

export function apiDelete<T>(path: string, signal?: AbortSignal): Promise<T> {
  return requestJson<T>(path, {
    method: "DELETE",
    headers: { Accept: "application/json" },
    signal,
  });
}

export function apiUpload<T>(
  path: string,
  formData: FormData,
  signal?: AbortSignal,
): Promise<T> {
  return requestJson<T>(path, {
    method: "POST",
    headers: { Accept: "application/json" },
    body: formData,
    signal,
  });
}

export { API_BASE_URL };
