export interface MeResponse {
  email: string;
  role: string;
  tenant_slug: string;
  tenant_name: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  tenant_slug: string;
  email: string;
}

export interface DocumentInfo {
  source_file: string;
  chunks: number;
}

export interface IngestResponse {
  message: string;
  chunks_stored: number;
  tokens_embedded: number;
}

export interface SourceCitation {
  n: number;
  source_file: string;
  section_header: string | null;
  preview: string;
  full_text: string;
  from_web: boolean;
}

export type GroundingGrade = "grounded" | "hallucinated" | "refused";

export interface QueryResponse {
  answer: string;
  sources: SourceCitation[];
  grounding_grade: GroundingGrade;
  used_web_search: boolean;
  latency_ms: number;
}
