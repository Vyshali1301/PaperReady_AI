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

export interface ReferenceVerificationItem {
  id: string;
  ref_id: string;
  ref_index: number;
  raw_text: string;
  extracted_title: string | null;
  extracted_authors: string | null;
  extracted_year: string | null;
  extracted_doi: string | null;
  verification_status:
    | "VERIFIED"
    | "METADATA_MISMATCH"
    | "PARTIALLY_VERIFIED"
    | "NOT_FOUND"
    | "CONFLICTING_RECORDS"
    | "VERIFICATION_UNAVAILABLE"
    | string;
  matched_record: Record<string, unknown> | null;
  identity_evidence?: {
    identity_level?: string;
    title_similarity?: number;
    author_overlap_score?: number;
    doi_match?: boolean;
    year_comparison?: { cited_year?: number | null; candidate_year?: number | null; year_diff?: number | null };
    author_comparison?: { cited_authors?: string | null; candidate_authors?: string | null; provider_authors_missing?: boolean };
    manual_verification_recommended?: boolean;
  } | null;
  mismatched_fields: Array<{ field: string; cited?: string; published?: string }>;
  source_provider: string | null;
  source_url: string | null;
  doi_resolves: boolean | null;
  explanation: string;
  providers_checked: Array<{
    provider: string;
    reachable: boolean;
    status?: string | null;
    query?: string | null;
    timestamp?: string | null;
    error?: string | null;
    hits: number;
  }>;
  is_cached: boolean;
  verified_at: string | null;
}

export interface ReferenceVerificationResponse {
  document_id: string;
  summary: {
    total_references: number;
    VERIFIED: number;
    METADATA_MISMATCH: number;
    PARTIALLY_VERIFIED: number;
    NOT_FOUND: number;
    CONFLICTING_RECORDS: number;
    VERIFICATION_UNAVAILABLE: number;
  };
  items: ReferenceVerificationItem[];
}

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

  verifyReferences(
    documentId: string,
    useCache = true,
    retryIncompleteOnly = false,
    signal?: AbortSignal,
  ): Promise<ReferenceVerificationResponse> {
    return apiPost<ReferenceVerificationResponse>(
      `/api/v1/documents/${documentId}/references/verify?use_cache=${useCache ? "true" : "false"}&retry_incomplete_only=${retryIncompleteOnly ? "true" : "false"}`,
      {},
      signal,
    );
  },

  getReferenceVerifications(
    documentId: string,
    signal?: AbortSignal,
  ): Promise<ReferenceVerificationResponse> {
    return apiGet<ReferenceVerificationResponse>(
      `/api/v1/documents/${documentId}/references/verifications`,
      signal,
    );
  },
};
