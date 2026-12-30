import type { PaginatedResponse } from "./api";

export interface ConferenceCreateRequest {
  name: string;
  official_url: string;
  acronym?: string | null;
  description?: string | null;
  year?: number | null;
  edition_label?: string;
  location?: string | null;
}

export interface ConferenceUpdateRequest {
  name?: string | null;
  acronym?: string | null;
  official_url?: string | null;
  description?: string | null;
}

export interface ConferenceEditionCreateRequest {
  year?: number | null;
  edition_label?: string;
  official_url: string;
  location?: string | null;
}

export interface ConferenceEditionResponse {
  id: string;
  conference_id: string;
  year: number | null;
  edition_label: string;
  official_url: string;
  location: string | null;
  requirements_confirmed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConferenceResponse {
  id: string;
  name: string;
  acronym: string | null;
  official_url: string;
  description: string | null;
  created_at: string;
  updated_at: string;
  editions: ConferenceEditionResponse[];
}

export type ConferenceListResponse = PaginatedResponse<ConferenceResponse>;

export interface ConferenceDeleteResponse {
  id: string;
  deleted: boolean;
  message: string;
}

export interface ConferenceExtractRequest {
  refresh?: boolean;
  additional_urls?: string[];
}

export interface ConferenceSourceResponse {
  id: string;
  edition_id: string;
  url: string;
  page_type: string;
  page_title: string | null;
  last_fetched_at: string | null;
  http_status: number | null;
  fetch_status: string;
  error_message: string | null;
}

export interface ConferenceEvidenceResponse {
  id: string;
  requirement_id: string;
  source_id: string | null;
  source_url: string;
  source_page_title: string | null;
  retrieved_at: string;
  supporting_excerpt: string;
  extraction_method: string;
  notes: string | null;
}

export interface ConferenceRequirementResponse {
  id: string;
  edition_id: string;
  extraction_run_id: string;
  category: string;
  requirement_key: string;
  raw_text: string;
  normalized_value: Record<string, unknown> | null;
  value_fingerprint: string;
  unit: string | null;
  conditions: string | null;
  verification_status:
    | "VERIFIED"
    | "UNCERTAIN"
    | "CONFLICTING"
    | "EXPIRED"
    | "UNKNOWN"
    | string;
  is_current: boolean;
  created_at: string;
  updated_at: string;
  evidence_items: ConferenceEvidenceResponse[];
}

export interface ConferenceExtractionRunResponse {
  id: string;
  edition_id: string;
  run_number: number;
  status: "PROCESSING" | "COMPLETED" | "PARTIAL" | "FAILED" | string;
  is_refresh: boolean;
  pages_attempted: number;
  pages_succeeded: number;
  reference_timestamp: string;
  timezone_assumptions: Record<string, unknown>;
  changes_summary: Record<string, unknown> | null;
  limitations: string[] | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface FormattingStandardDecision {
  standard_code: string;
  standard_label: string;
  selection_mode: "CONFERENCE_TEMPLATE" | "CONFERENCE_EXPLICIT" | "IEEE_DEFAULT" | "IEEE_PROVISIONAL" | string;
  reason_message: string;
  is_provisional: boolean;
  has_official_template: boolean;
  baseline_specs: Record<string, unknown>;
}

export interface ConferenceSummaryResponse {
  conference: Record<string, unknown>;
  edition: Record<string, unknown>;
  formatting_standard?: FormattingStandardDecision | null;
  latest_extraction: Record<string, unknown> | null;
  important_dates: Array<Record<string, unknown>>;
  formatting_rules: Array<Record<string, unknown>>;
  submission_instructions: Array<Record<string, unknown>>;
  expired_items: Array<Record<string, unknown>>;
  uncertain_or_conflicting: Array<Record<string, unknown>>;
  sources: Array<Record<string, unknown>>;
}

export interface ConferenceAnalyzeUrlRequest {
  official_url: string;
  name?: string | null;
  acronym?: string | null;
  year?: number | null;
  edition_label?: string;
  additional_urls?: string[];
}

export interface ConferenceAnalyzeUrlResponse {
  conference: ConferenceResponse;
  edition: ConferenceEditionResponse;
  extraction_run: ConferenceExtractionRunResponse;
  summary: ConferenceSummaryResponse;
  website_accessible: boolean;
  access_error: string | null;
}
