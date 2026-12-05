export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  database: string;
}

export interface ModuleSummary {
  id: string;
  name: string;
  package: string;
  status: "planned" | "in_progress" | "implemented";
  description: string;
}

export interface SystemStatusResponse {
  application: string;
  version: string;
  phase: string;
  database_engine: "postgresql";
  database_connected: boolean;
  database_status: string;
  modules: ModuleSummary[];
}
