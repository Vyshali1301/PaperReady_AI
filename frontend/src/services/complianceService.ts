import { apiGet, apiPost } from "./apiClient";
import type {
  AssessmentComparisonResponse,
  AssessmentEvidenceResponse,
  ComplianceAssessmentDetailResponse,
  ComplianceAssessmentListResponse,
  ComplianceFindingResponse,
  ComplianceReportResponse,
  CreateAssessmentRequest,
  ReadinessAssessmentResponse,
  RecommendationResponse,
} from "../types/compliance";

export const complianceService = {
  createAssessment(
    payload: CreateAssessmentRequest,
    signal?: AbortSignal,
  ): Promise<ComplianceAssessmentDetailResponse> {
    return apiPost<ComplianceAssessmentDetailResponse>(
      "/api/v1/compliance/assessments",
      payload,
      signal,
    );
  },

  listAssessments(
    options?: {
      skip?: number;
      limit?: number;
      documentId?: string;
      editionId?: string;
    },
    signal?: AbortSignal,
  ): Promise<ComplianceAssessmentListResponse> {
    const params = new URLSearchParams({
      skip: String(options?.skip ?? 0),
      limit: String(options?.limit ?? 20),
    });
    if (options?.documentId) params.set("document_id", options.documentId);
    if (options?.editionId) params.set("edition_id", options.editionId);
    return apiGet<ComplianceAssessmentListResponse>(
      `/api/v1/compliance/assessments?${params.toString()}`,
      signal,
    );
  },

  compare(
    baselineId: string,
    targetId: string,
    signal?: AbortSignal,
  ): Promise<AssessmentComparisonResponse> {
    const params = new URLSearchParams({
      baseline_id: baselineId,
      target_id: targetId,
    });
    return apiGet<AssessmentComparisonResponse>(
      `/api/v1/compliance/assessments/compare?${params.toString()}`,
      signal,
    );
  },

  getById(
    assessmentId: string,
    signal?: AbortSignal,
  ): Promise<ComplianceAssessmentDetailResponse> {
    return apiGet<ComplianceAssessmentDetailResponse>(
      `/api/v1/compliance/assessments/${assessmentId}`,
      signal,
    );
  },

  getFindings(
    assessmentId: string,
    options?: { status?: string; category?: string },
    signal?: AbortSignal,
  ): Promise<ComplianceFindingResponse[]> {
    const params = new URLSearchParams();
    if (options?.status) params.set("status", options.status);
    if (options?.category) params.set("category", options.category);
    const qs = params.toString();
    return apiGet<ComplianceFindingResponse[]>(
      `/api/v1/compliance/assessments/${assessmentId}/findings${qs ? `?${qs}` : ""}`,
      signal,
    );
  },

  getRecommendations(
    assessmentId: string,
    priority?: string,
    signal?: AbortSignal,
  ): Promise<RecommendationResponse[]> {
    const params = new URLSearchParams();
    if (priority) params.set("priority", priority);
    const qs = params.toString();
    return apiGet<RecommendationResponse[]>(
      `/api/v1/compliance/assessments/${assessmentId}/recommendations${qs ? `?${qs}` : ""}`,
      signal,
    );
  },

  getReadiness(
    assessmentId: string,
    signal?: AbortSignal,
  ): Promise<ReadinessAssessmentResponse> {
    return apiGet<ReadinessAssessmentResponse>(
      `/api/v1/compliance/assessments/${assessmentId}/readiness`,
      signal,
    );
  },

  getEvidence(
    assessmentId: string,
    signal?: AbortSignal,
  ): Promise<AssessmentEvidenceResponse[]> {
    return apiGet<AssessmentEvidenceResponse[]>(
      `/api/v1/compliance/assessments/${assessmentId}/evidence`,
      signal,
    );
  },

  getReport(
    assessmentId: string,
    signal?: AbortSignal,
  ): Promise<ComplianceReportResponse> {
    return apiGet<ComplianceReportResponse>(
      `/api/v1/compliance/assessments/${assessmentId}/report`,
      signal,
    );
  },
};
