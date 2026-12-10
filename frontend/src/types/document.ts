import type { PaginatedResponse } from "./api";

export type ProcessingStatus =
  | "UPLOADED"
  | "VALIDATING"
  | "EXTRACTING"
  | "EXTRACTED"
  | "FAILED";

export type ExtractionStatus = "PENDING" | "COMPLETED" | "FAILED";

export interface DocumentSummaryResponse {
  id: string;
  original_filename: string;
  file_extension: string;
  file_size: number;
  content_type: string;
  file_hash: string;
  upload_timestamp: string;
  processing_status: ProcessingStatus | string;
  extraction_status: ExtractionStatus | string;
  document_metadata: Record<string, unknown> | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export type DocumentListResponse = PaginatedResponse<DocumentSummaryResponse>;

export interface DocumentContentResponse {
  id: string;
  original_filename: string;
  processing_status: string;
  extraction_status: string;
  document_metadata: Record<string, unknown> | null;
  extracted_content: Record<string, unknown> | null;
  error_message: string | null;
}

export interface DocumentDeleteResponse {
  id: string;
  deleted: boolean;
  message: string;
}
