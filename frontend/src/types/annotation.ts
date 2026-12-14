export type ArtifactType = "ANNOTATED_DOCX" | "ANNOTATED_PDF";

export type ArtifactStatus = "PENDING" | "GENERATING" | "COMPLETED" | "FAILED";

export type AnnotationStatus =
  | "APPLIED"
  | "SKIPPED_UNANCHORED"
  | "SKIPPED_AMBIGUOUS"
  | "SKIPPED_OVERLAP"
  | "SKIPPED_UNSUPPORTED"
  | "FAILED";

export type AnchorMatchMethod = "EXACT" | "FUZZY" | "SECTION_ONLY" | "UNANCHORED";

export interface DocumentLocationAnchorResponse {
  id: string;
  document_id: string;
  document_analysis_id: string | null;
  compliance_assessment_id: string | null;
  finding_id: string;
  analysis_module: string;
  issue_category: string;
  severity: string;
  source_format: string;
  section_name: string | null;
  heading_text: string | null;
  paragraph_index: number | null;
  page_number: number | null;
  block_index: number | null;
  bbox: number[] | null;
  table_index: number | null;
  table_row_index: number | null;
  table_col_index: number | null;
  char_start: number | null;
  char_end: number | null;
  exact_excerpt: string | null;
  context_before: string | null;
  context_after: string | null;
  matching_method: AnchorMatchMethod | string;
  matching_confidence: number;
  explanation: string;
  created_at: string;
}

export interface DocumentAnchorListResponse {
  document_id: string;
  total: number;
  items: DocumentLocationAnchorResponse[];
}

export interface GenerateAnnotationArtifactRequest {
  analysis_id?: string | null;
  assessment_id?: string | null;
  force_regenerate?: boolean;
}

export interface GeneratedArtifactResponse {
  id: string;
  document_id: string;
  document_analysis_id: string | null;
  compliance_assessment_id: string | null;
  artifact_type: ArtifactType | string;
  status: ArtifactStatus | string;
  version_number: number;
  download_filename: string;
  file_size: number | null;
  file_hash: string | null;
  applied_count: number;
  skipped_count: number;
  error_message: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ArtifactListResponse {
  document_id: string;
  total: number;
  items: GeneratedArtifactResponse[];
}

export interface FindingAnnotationResponse {
  id: string;
  document_id: string;
  artifact_id: string | null;
  anchor_id: string | null;
  finding_id: string;
  analysis_module: string;
  annotation_type: string;
  annotation_status: AnnotationStatus | string;
  exact_excerpt: string | null;
  comment_text: string | null;
  highlight_color: string | null;
  page_number: number | null;
  bbox: number[] | null;
  severity: string;
  match_method: string;
  confidence: number;
  reason: string | null;
  created_at: string;
}

export interface AnnotationListResponse {
  document_id: string;
  total: number;
  items: FindingAnnotationResponse[];
}

export interface AnnotationsByModuleResponse {
  document_id: string;
  artifact_id: string;
  total: number;
  modules: Record<string, FindingAnnotationResponse[]>;
}

export interface SkippedAnnotationSummaryItem {
  finding_id: string;
  analysis_module: string;
  annotation_status: string;
  severity: string;
  page_number: number | null;
  reason: string | null;
}

export interface ArtifactSummaryResponse {
  artifact_id: string;
  document_id: string;
  artifact_type: string;
  status: string;
  version_number: number;
  download_filename: string;
  total_eligible_findings: number;
  applied_count: number;
  skipped_count: number;
  unsupported_locations_count: number;
  counts_by_status: Record<string, number>;
  counts_by_severity: Record<string, number>;
  counts_by_module: Record<string, number>;
  skipped_reasons: SkippedAnnotationSummaryItem[];
  created_at: string;
  completed_at: string | null;
}
