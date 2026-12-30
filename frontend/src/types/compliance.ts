import type { PaginatedResponse } from "./api";

export type ComplianceStatus =
  | "PASS"
  | "ISSUE"
  | "WARNING"
  | "UNKNOWN"
  | "NOT_APPLICABLE";

export type ReadinessCategory =
  | "NOT_READY"
  | "NEEDS_REVIEW"
  | "READY_WITH_LIMITATIONS"
  | "READY";

export interface CreateAssessmentRequest {
  document_id: string;
  conference_id: string;
  edition_id: string;
}

export interface AssessmentEvidenceResponse {
  id: string;
  finding_id: string;
  conference_evidence_id: string | null;
  document_analysis_id: string | null;
  evidence_type: string;
  source_reference: string;
  excerpt: string;
  created_at: string;
}

export interface ComplianceFindingResponse {
  id: string;
  assessment_id: string;
  conference_requirement_id: string | null;
  rule_id: string;
  rule_version: string;
  category: string;
  requirement_key: string;
  status: ComplianceStatus | string;
  severity: string;
  explanation: string;
  actual_value: Record<string, unknown> | null;
  expected_value: Record<string, unknown> | null;
  comparison_details: Record<string, unknown> | null;
  limitation: string | null;
  created_at: string;
  evidence_items: AssessmentEvidenceResponse[];
}

export interface RecommendationResponse {
  id: string;
  assessment_id: string;
  finding_id: string;
  rule_id: string;
  rule_version: string;
  priority: "high" | "medium" | "low" | string;
  affected_area: string;
  suggested_action: string;
  explanation: string;
  supporting_evidence: string[] | null;
  created_at: string;
}

export interface ReadinessBreakdown {
  confirmed_issues: number;
  conference_warnings: number;
  intrinsic_warnings: number;
  advisory_warnings: number;
  advisory_passes: number;
  primary_passes: number;
  unknown_checks: number;
  not_applicable: number;
  total_detailed_warnings: number;
}

export interface ReadinessAssessmentResponse {
  id: string;
  assessment_id: string;
  overall_category: ReadinessCategory | string;
  total_applicable: number;
  pass_count: number;
  issue_count: number;
  warning_count: number;
  unknown_count: number;
  not_applicable_count: number;
  breakdown?: ReadinessBreakdown | null;
  critical_issues: string[] | null;
  unresolved_requirements: string[] | null;
  limitations: string[] | null;
  explanation: string;
  rule_version: string;
  created_at: string;
  updated_at: string;
}

export interface ComplianceAssessmentSummaryResponse {
  id: string;
  document_id: string;
  document_analysis_id: string;
  conference_id: string;
  edition_id: string;
  extraction_run_id: string | null;
  rule_version: string;
  status: "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED" | string;
  requirement_snapshot_count: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  readiness: ReadinessAssessmentResponse | null;
}

export interface ComplianceAssessmentDetailResponse
  extends ComplianceAssessmentSummaryResponse {
  requirement_snapshots: Array<Record<string, unknown>> | null;
  findings: ComplianceFindingResponse[];
  recommendations: RecommendationResponse[];
}

export type ComplianceAssessmentListResponse =
  PaginatedResponse<ComplianceAssessmentSummaryResponse>;

export interface AssessmentComparisonResponse {
  baseline_assessment_id: string;
  target_assessment_id: string;
  readiness_change: {
    baseline_category: string | null;
    target_category: string | null;
    changed: boolean;
  };
  new_findings: Array<Record<string, unknown>>;
  resolved_findings: Array<Record<string, unknown>>;
  changed_statuses: Array<Record<string, unknown>>;
  added_recommendations: Array<Record<string, unknown>>;
  removed_recommendations: Array<Record<string, unknown>>;
  changed_requirement_snapshots: Array<Record<string, unknown>>;
}

export interface ComplianceReportResponse {
  assessment_metadata: Record<string, unknown>;
  document: Record<string, unknown>;
  conference: Record<string, unknown>;
  requirement_snapshots: Array<Record<string, unknown>>;
  formatting_standard?: Record<string, unknown> | null;
  findings_by_category: Record<string, Array<Record<string, unknown>>>;
  recommendations_by_priority: Record<string, Array<Record<string, unknown>>>;
  readiness: Record<string, unknown> | null;
  reference_verification_summary?: Record<string, unknown> | null;
  reference_verifications?: Array<Record<string, unknown>>;
  unknown_and_unevaluable: Array<Record<string, unknown>>;
  evidence_references: Array<Record<string, unknown>>;
  limitations: string[];
}
