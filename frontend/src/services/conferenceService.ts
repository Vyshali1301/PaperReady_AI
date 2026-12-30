import { apiDelete, apiGet, apiPatch, apiPost, apiUpload } from "./apiClient";
import type {
  ConferenceAnalyzeUrlRequest,
  ConferenceAnalyzeUrlResponse,
  ConferenceCreateRequest,
  ConferenceDeleteResponse,
  ConferenceEditionCreateRequest,
  ConferenceEditionResponse,
  ConferenceExtractRequest,
  ConferenceExtractionRunResponse,
  ConferenceListResponse,
  ConferenceRequirementResponse,
  ConferenceResponse,
  ConferenceSourceResponse,
  ConferenceSummaryResponse,
  ConferenceUpdateRequest,
} from "../types/conference";

export const conferenceService = {
  create(payload: ConferenceCreateRequest, signal?: AbortSignal): Promise<ConferenceResponse> {
    return apiPost<ConferenceResponse>("/api/v1/conferences", payload, signal);
  },

  list(skip = 0, limit = 20, signal?: AbortSignal): Promise<ConferenceListResponse> {
    const params = new URLSearchParams({
      skip: String(skip),
      limit: String(limit),
    });
    return apiGet<ConferenceListResponse>(`/api/v1/conferences?${params.toString()}`, signal);
  },

  getById(conferenceId: string, signal?: AbortSignal): Promise<ConferenceResponse> {
    return apiGet<ConferenceResponse>(`/api/v1/conferences/${conferenceId}`, signal);
  },

  update(
    conferenceId: string,
    payload: ConferenceUpdateRequest,
    signal?: AbortSignal,
  ): Promise<ConferenceResponse> {
    return apiPatch<ConferenceResponse>(`/api/v1/conferences/${conferenceId}`, payload, signal);
  },

  delete(conferenceId: string, signal?: AbortSignal): Promise<ConferenceDeleteResponse> {
    return apiDelete<ConferenceDeleteResponse>(`/api/v1/conferences/${conferenceId}`, signal);
  },

  createEdition(
    conferenceId: string,
    payload: ConferenceEditionCreateRequest,
    signal?: AbortSignal,
  ): Promise<ConferenceEditionResponse> {
    return apiPost<ConferenceEditionResponse>(
      `/api/v1/conferences/${conferenceId}/editions`,
      payload,
      signal,
    );
  },

  getEdition(
    conferenceId: string,
    editionId: string,
    signal?: AbortSignal,
  ): Promise<ConferenceEditionResponse> {
    return apiGet<ConferenceEditionResponse>(
      `/api/v1/conferences/${conferenceId}/editions/${editionId}`,
      signal,
    );
  },

  extract(
    conferenceId: string,
    editionId: string,
    payload: ConferenceExtractRequest = { refresh: false, additional_urls: [] },
    signal?: AbortSignal,
  ): Promise<ConferenceExtractionRunResponse> {
    return apiPost<ConferenceExtractionRunResponse>(
      `/api/v1/conferences/${conferenceId}/editions/${editionId}/extract`,
      payload,
      signal,
    );
  },

  listExtractions(
    conferenceId: string,
    editionId: string,
    signal?: AbortSignal,
  ): Promise<ConferenceExtractionRunResponse[]> {
    return apiGet<ConferenceExtractionRunResponse[]>(
      `/api/v1/conferences/${conferenceId}/editions/${editionId}/extractions`,
      signal,
    );
  },

  listRequirements(
    conferenceId: string,
    editionId: string,
    options?: {
      category?: string;
      status?: string;
      includeHistory?: boolean;
    },
    signal?: AbortSignal,
  ): Promise<ConferenceRequirementResponse[]> {
    const params = new URLSearchParams();
    if (options?.category) params.set("category", options.category);
    if (options?.status) params.set("status", options.status);
    if (options?.includeHistory) params.set("include_history", "true");
    const qs = params.toString();
    return apiGet<ConferenceRequirementResponse[]>(
      `/api/v1/conferences/${conferenceId}/editions/${editionId}/requirements${qs ? `?${qs}` : ""}`,
      signal,
    );
  },

  listSources(
    conferenceId: string,
    editionId: string,
    signal?: AbortSignal,
  ): Promise<ConferenceSourceResponse[]> {
    return apiGet<ConferenceSourceResponse[]>(
      `/api/v1/conferences/${conferenceId}/editions/${editionId}/sources`,
      signal,
    );
  },

  getSummary(
    conferenceId: string,
    editionId: string,
    signal?: AbortSignal,
  ): Promise<ConferenceSummaryResponse> {
    return apiGet<ConferenceSummaryResponse>(
      `/api/v1/conferences/${conferenceId}/editions/${editionId}/summary`,
      signal,
    );
  },

  analyzeUrl(
    payload: ConferenceAnalyzeUrlRequest,
    signal?: AbortSignal,
  ): Promise<ConferenceAnalyzeUrlResponse> {
    return apiPost<ConferenceAnalyzeUrlResponse>("/api/v1/conferences/analyze-url", payload, signal);
  },

  submitManualGuidelines(
    conferenceId: string,
    editionId: string,
    params: { guidelinesText?: string; templateFile?: File | null },
    signal?: AbortSignal,
  ): Promise<ConferenceSummaryResponse> {
    const form = new FormData();
    if (params.guidelinesText?.trim()) {
      form.append("guidelines_text", params.guidelinesText);
    }
    if (params.templateFile) {
      form.append("template_file", params.templateFile);
    }
    return apiUpload<ConferenceSummaryResponse>(
      `/api/v1/conferences/${conferenceId}/editions/${editionId}/manual-guidelines`,
      form,
      signal,
    );
  },

  confirmRequirements(
    conferenceId: string,
    editionId: string,
    signal?: AbortSignal,
  ): Promise<ConferenceEditionResponse> {
    return apiPost<ConferenceEditionResponse>(
      `/api/v1/conferences/${conferenceId}/editions/${editionId}/confirm`,
      {},
      signal,
    );
  },
};
