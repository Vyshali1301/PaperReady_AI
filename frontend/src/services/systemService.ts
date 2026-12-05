import { apiGet } from "./apiClient";
import type { HealthResponse, SystemStatusResponse } from "../types/system";

export const systemService = {
  getHealth(signal?: AbortSignal): Promise<HealthResponse> {
    return apiGet<HealthResponse>("/health", signal);
  },

  getSystemStatus(signal?: AbortSignal): Promise<SystemStatusResponse> {
    return apiGet<SystemStatusResponse>("/api/v1/system/status", signal);
  },
};
