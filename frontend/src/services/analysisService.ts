import { apiGet, apiPost } from "./apiClient";
import type {
  AnalysisStatusResponse,
  AnalyzeDocumentRequest,
  CitationsAnalysisResponse,
  CrossReferencesAnalysisResponse,
  DocumentAnalysisResponse,
  FiguresTablesAnalysisResponse,
  SectionAnalysisResponse,
  WritingRiskAnalysisResponse,
} from "../types/analysis";

export const analysisService = {
  trigger(
    documentId: string,
    payload: AnalyzeDocumentRequest = { verify_external_references: false },
    signal?: AbortSignal,
  ): Promise<DocumentAnalysisResponse> {
    return apiPost<DocumentAnalysisResponse>(
      `/api/v1/documents/${documentId}/analyze`,
      payload,
      signal,
    );
  },

  getFull(documentId: string, signal?: AbortSignal): Promise<DocumentAnalysisResponse> {
    return apiGet<DocumentAnalysisResponse>(`/api/v1/documents/${documentId}/analysis`, signal);
  },

  getStatus(documentId: string, signal?: AbortSignal): Promise<AnalysisStatusResponse> {
    return apiGet<AnalysisStatusResponse>(
      `/api/v1/documents/${documentId}/analysis/status`,
      signal,
    );
  },

  getSections(documentId: string, signal?: AbortSignal): Promise<SectionAnalysisResponse> {
    return apiGet<SectionAnalysisResponse>(
      `/api/v1/documents/${documentId}/analysis/sections`,
      signal,
    );
  },

  getFiguresTables(
    documentId: string,
    signal?: AbortSignal,
  ): Promise<FiguresTablesAnalysisResponse> {
    return apiGet<FiguresTablesAnalysisResponse>(
      `/api/v1/documents/${documentId}/analysis/figures-tables`,
      signal,
    );
  },

  getCrossReferences(
    documentId: string,
    signal?: AbortSignal,
  ): Promise<CrossReferencesAnalysisResponse> {
    return apiGet<CrossReferencesAnalysisResponse>(
      `/api/v1/documents/${documentId}/analysis/cross-references`,
      signal,
    );
  },

  getCitations(documentId: string, signal?: AbortSignal): Promise<CitationsAnalysisResponse> {
    return apiGet<CitationsAnalysisResponse>(
      `/api/v1/documents/${documentId}/analysis/citations`,
      signal,
    );
  },

  getWritingRisk(documentId: string, signal?: AbortSignal): Promise<WritingRiskAnalysisResponse> {
    return apiGet<WritingRiskAnalysisResponse>(
      `/api/v1/documents/${documentId}/analysis/writing-risk`,
      signal,
    );
  },
};
