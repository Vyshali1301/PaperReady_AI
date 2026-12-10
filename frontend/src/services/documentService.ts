import { apiDelete, apiGet, apiUpload } from "./apiClient";
import type {
  DocumentContentResponse,
  DocumentDeleteResponse,
  DocumentListResponse,
  DocumentSummaryResponse,
} from "../types/document";

export const documentService = {
  upload(file: File, signal?: AbortSignal): Promise<DocumentSummaryResponse> {
    const formData = new FormData();
    formData.append("file", file);
    return apiUpload<DocumentSummaryResponse>("/api/v1/documents/upload", formData, signal);
  },

  list(skip = 0, limit = 20, signal?: AbortSignal): Promise<DocumentListResponse> {
    const params = new URLSearchParams({
      skip: String(skip),
      limit: String(limit),
    });
    return apiGet<DocumentListResponse>(`/api/v1/documents?${params.toString()}`, signal);
  },

  getById(documentId: string, signal?: AbortSignal): Promise<DocumentSummaryResponse> {
    return apiGet<DocumentSummaryResponse>(`/api/v1/documents/${documentId}`, signal);
  },

  getContent(documentId: string, signal?: AbortSignal): Promise<DocumentContentResponse> {
    return apiGet<DocumentContentResponse>(`/api/v1/documents/${documentId}/content`, signal);
  },

  delete(documentId: string, signal?: AbortSignal): Promise<DocumentDeleteResponse> {
    return apiDelete<DocumentDeleteResponse>(`/api/v1/documents/${documentId}`, signal);
  },
};
