import { API_BASE_URL, apiGet, apiPost } from "./apiClient";
import type {
  AnnotationListResponse,
  AnnotationsByModuleResponse,
  ArtifactListResponse,
  ArtifactSummaryResponse,
  DocumentAnchorListResponse,
  GenerateAnnotationArtifactRequest,
  GeneratedArtifactResponse,
} from "../types/annotation";

export const annotationService = {
  listAnchors(
    documentId: string,
    analysisId?: string,
    signal?: AbortSignal,
  ): Promise<DocumentAnchorListResponse> {
    const params = new URLSearchParams();
    if (analysisId) params.set("analysis_id", analysisId);
    const qs = params.toString();
    return apiGet<DocumentAnchorListResponse>(
      `/api/v1/documents/${documentId}/anchors${qs ? `?${qs}` : ""}`,
      signal,
    );
  },

  generate(
    documentId: string,
    payload?: GenerateAnnotationArtifactRequest,
    signal?: AbortSignal,
  ): Promise<GeneratedArtifactResponse> {
    return apiPost<GeneratedArtifactResponse>(
      `/api/v1/documents/${documentId}/annotations/generate`,
      payload ?? {},
      signal,
    );
  },

  listArtifacts(
    documentId: string,
    artifactType?: string,
    signal?: AbortSignal,
  ): Promise<ArtifactListResponse> {
    const params = new URLSearchParams();
    if (artifactType) params.set("artifact_type", artifactType);
    const qs = params.toString();
    return apiGet<ArtifactListResponse>(
      `/api/v1/documents/${documentId}/artifacts${qs ? `?${qs}` : ""}`,
      signal,
    );
  },

  getArtifact(
    documentId: string,
    artifactId: string,
    signal?: AbortSignal,
  ): Promise<GeneratedArtifactResponse> {
    return apiGet<GeneratedArtifactResponse>(
      `/api/v1/documents/${documentId}/artifacts/${artifactId}`,
      signal,
    );
  },

  getArtifactSummary(
    documentId: string,
    artifactId: string,
    signal?: AbortSignal,
  ): Promise<ArtifactSummaryResponse> {
    return apiGet<ArtifactSummaryResponse>(
      `/api/v1/documents/${documentId}/artifacts/${artifactId}/summary`,
      signal,
    );
  },

  listArtifactAnnotations(
    documentId: string,
    artifactId: string,
    analysisModule?: string,
    signal?: AbortSignal,
  ): Promise<AnnotationListResponse> {
    const params = new URLSearchParams();
    if (analysisModule) params.set("analysis_module", analysisModule);
    const qs = params.toString();
    return apiGet<AnnotationListResponse>(
      `/api/v1/documents/${documentId}/artifacts/${artifactId}/annotations${qs ? `?${qs}` : ""}`,
      signal,
    );
  },

  listArtifactSkippedAnnotations(
    documentId: string,
    artifactId: string,
    analysisModule?: string,
    signal?: AbortSignal,
  ): Promise<AnnotationListResponse> {
    const params = new URLSearchParams();
    if (analysisModule) params.set("analysis_module", analysisModule);
    const qs = params.toString();
    return apiGet<AnnotationListResponse>(
      `/api/v1/documents/${documentId}/artifacts/${artifactId}/annotations/skipped${qs ? `?${qs}` : ""}`,
      signal,
    );
  },

  getArtifactAnnotationsByModule(
    documentId: string,
    artifactId: string,
    signal?: AbortSignal,
  ): Promise<AnnotationsByModuleResponse> {
    return apiGet<AnnotationsByModuleResponse>(
      `/api/v1/documents/${documentId}/artifacts/${artifactId}/annotations/by-module`,
      signal,
    );
  },

  getArtifactDownloadUrl(documentId: string, artifactId: string): string {
    return `${API_BASE_URL}/api/v1/documents/${documentId}/artifacts/${artifactId}/download`;
  },
};
