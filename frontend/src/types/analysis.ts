export type FindingStatus = "PASS" | "WARNING" | "ISSUE" | "UNKNOWN";
export type FindingSeverity = "info" | "low" | "medium" | "high";
export type FindingConfidence = "high" | "medium" | "low" | "uncertain";

export interface FindingSchema {
  module_name: string;
  finding_id: string;
  status: FindingStatus;
  severity: FindingSeverity;
  short_description: string;
  detailed_explanation: string;
  evidence: string[];
  location: string | null;
  confidence: FindingConfidence | null;
  limitations: string | null;
  suggested_action: string | null;
}

export interface AnalyzeDocumentRequest {
  verify_external_references?: boolean;
}

export interface AnalysisStatusResponse {
  id: string;
  document_id: string;
  analysis_version: string;
  status: "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED" | string;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentAnalysisResponse extends AnalysisStatusResponse {
  structure_result: Record<string, unknown> | null;
  section_result: Record<string, unknown> | null;
  figures_tables_result: Record<string, unknown> | null;
  cross_reference_result: Record<string, unknown> | null;
  citations_result: Record<string, unknown> | null;
  references_result: Record<string, unknown> | null;
  writing_risk_result: Record<string, unknown> | null;
  findings: FindingSchema[] | null;
}

export interface SectionAnalysisResponse {
  document_id: string;
  analysis_id: string;
  status: string;
  structure_result: Record<string, unknown> | null;
  section_result: Record<string, unknown> | null;
  findings: FindingSchema[];
}

export interface FiguresTablesAnalysisResponse {
  document_id: string;
  analysis_id: string;
  status: string;
  figures_tables_result: Record<string, unknown> | null;
  findings: FindingSchema[];
}

export interface CrossReferencesAnalysisResponse {
  document_id: string;
  analysis_id: string;
  status: string;
  cross_reference_result: Record<string, unknown> | null;
  findings: FindingSchema[];
}

export interface CitationsAnalysisResponse {
  document_id: string;
  analysis_id: string;
  status: string;
  citations_result: Record<string, unknown> | null;
  references_result: Record<string, unknown> | null;
  findings: FindingSchema[];
}

export interface WritingRiskAnalysisResponse {
  document_id: string;
  analysis_id: string;
  status: string;
  writing_risk_result: Record<string, unknown> | null;
  findings: FindingSchema[];
}
