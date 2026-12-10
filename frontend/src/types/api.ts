export interface BackendErrorDetail {
  code?: string;
  message?: string;
  details?: unknown;
}

export interface BackendErrorEnvelope {
  error?: BackendErrorDetail;
  detail?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  skip: number;
  limit: number;
}
