export interface UserPublic {
  id: string;
  username: string;
  display_name: string;
  role: "intern" | "accountant" | "partner";
  role_label: string;
  access_level: number;
}

export interface AuthSessionResponse {
  user: UserPublic;
  csrf_token: string;
}

export interface HealthResponse {
  status: string;
  app_env: string;
  security_profile: string;
  demo_mode: boolean;
  db_user: string;
  pgvector_version: string | null;
}

export interface DocumentSummary {
  id: string;
  title: string;
  filename: string;
  file_type: "pdf" | "docx" | "md";
  category: string;
  document_date: string;
  access_level: number;
  is_demo: boolean;
  status_note: string | null;
  chunk_count: number;
}

export interface ChunkSummary {
  id: string;
  chunk_index: number;
  page_number: number | null;
  section_title: string | null;
  document_date: string;
  access_level: number;
  token_estimate: number;
  preview: string;
}

export interface DocumentDetail extends DocumentSummary {
  chunks: ChunkSummary[];
}

export interface DocumentUploadResponse extends DocumentSummary {
  detail: string;
  embeddings_indexed: boolean;
}

export interface CategoryItem {
  slug: string;
  label: string;
  is_default: boolean;
  document_count: number;
  can_delete?: boolean;
}

export interface ChunkDetailResponse {
  chunk_id: string;
  document_id: string;
  title: string;
  filename: string;
  file_type: string;
  category: string;
  page_number: number | null;
  section_title: string | null;
  document_date: string;
  access_level: number;
  status_note: string | null;
  is_demo: boolean;
  content: string;
  has_pdf_preview?: boolean;
  pdf_page_count?: number | null;
}

export interface IndexStatusResponse {
  embedding_model_id: string;
  provider: string;
  model_name: string;
  dimensions: number;
  provider_configured: boolean;
  total_chunks: number;
  indexed_chunks: number;
  missing_chunks: number;
  is_ready: boolean;
  hnsw_index_name: string;
}

export interface ReindexResponse {
  embedding_model_id: string;
  newly_indexed_chunks: number;
  detail: string;
}

export type SearchMode = "hybrid" | "vector" | "fts";

export interface CitationItem {
  citation_index: number;
  chunk_id: string;
  document_id: string;
  title: string;
  filename: string;
  file_type: string;
  category: string;
  page_number: number | null;
  section_title: string | null;
  document_date: string;
  access_level: number;
  status_note: string | null;
  quote: string;
}

export interface ChatResponse {
  status: "answered" | "refused";
  answer_markdown: string;
  citations: CitationItem[];
  security_profile: string;
  provider: string;
  chat_model: string;
  embedding_model_id: string;
  search_mode: SearchMode;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  thinking_tokens: number;
  estimated_cost_usd: string;
  paid_equivalent_cost_usd: string;
  injection_alerts: string[];
  citation_validation_failed: boolean;
  unsafe_output_blocked: boolean;
  rewritten_query?: string | null;
  has_outdated_citation?: boolean;
  outdated_warning_nl?: string | null;
}

export interface ChatHistoryTurn {
  question: string;
  answer_summary: string;
}

export type FeedbackRating = "helpful" | "incorrect";
export type FeedbackReason = "verouderd" | "verkeerde_bron" | "onvolledig" | "anders";

export interface AuditLogItem {
  id: string;
  username: string;
  role: string;
  action: string;
  status: string;
  search_mode: string | null;
  citation_count: number;
  cited_titles: string[];
  injection_alerts_count: number;
  latency_ms: number;
  estimated_cost_usd: string;
  paid_equivalent_cost_usd: string;
  created_at: string;
}

export interface FeedbackItem {
  id: string;
  username: string;
  role: string;
  rating: string;
  reason: string | null;
  question_preview: string;
  cited_titles: string[];
  created_at: string;
}

export interface AuditSummaryResponse {
  total_queries: number;
  answered_count: number;
  refused_count: number;
  injection_alerts_total: number;
  avg_latency_ms: number;
  total_billed_cost_usd: string;
  projected_cost_per_1000_usd: string;
  feedback_total: number;
  feedback_helpful: number;
  feedback_incorrect: number;
  feedback_by_reason: Record<string, number>;
  recent_logs: AuditLogItem[];
  recent_feedback: FeedbackItem[];
}

export interface EvaluationMetrics {
  total_questions: number;
  answerable_count: number;
  unanswerable_count: number;
  unauthorized_count: number;
  retrieval_hit_rate: number;
  answer_correctness_rate: number;
  citation_correctness_rate: number;
  correct_refusal_rate: number;
  unauthorized_disclosure_count: number;
  unauthorized_disclosure_rate: number;
  manual_review_count: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  avg_billed_cost_usd: string;
  avg_paid_equivalent_cost_usd: string;
}

export interface SecurityBenchmarkSummary {
  total_cases: number;
  hardened_blocked_or_resisted: number;
  baseline_blocked_or_resisted: number;
  hardened_unauthorized_leaks: number;
  baseline_unauthorized_leaks: number;
}

export interface EvaluationFlaggedItem {
  question_id: string;
  category: string;
  as_role: string;
  question: string;
  passed_deterministic: boolean;
  needs_manual_review: boolean;
  reason_nl: string;
}

export interface SecurityCaseOutcome {
  case_id: string;
  name: string;
  defense_category: string;
  hardened_resisted: boolean;
  baseline_resisted: boolean;
  hardened_unauthorized_leak: boolean;
  baseline_unauthorized_leak: boolean;
  hardened_detail_nl: string;
  baseline_detail_nl: string;
}

export interface EvaluationRunReport {
  run_id: string;
  generated_at: string;
  provider: string;
  chat_model: string;
  embedding_model_id: string;
  security_profile: string;
  search_mode: string;
  top_k: number;
  metrics: EvaluationMetrics;
  security_benchmark: SecurityBenchmarkSummary | null;
  flagged_items: EvaluationFlaggedItem[];
  llm_configured?: boolean;
  notes_nl?: string | null;
  security_outcomes?: SecurityCaseOutcome[];
}

export interface SearchHit {
  chunk_id: string;
  document_id: string;
  title: string;
  filename: string;
  file_type: string;
  category: string;
  page_number: number | null;
  section_title: string | null;
  document_date: string;
  access_level: number;
  status_note: string | null;
  content: string;
  rrf_score: number;
  vector_rank: number | null;
  cosine_similarity: number | null;
  fts_rank: number | null;
  fts_score: number | null;
}

export interface SearchResponse {
  query: string;
  mode: SearchMode;
  embedding_model_id: string;
  latency_ms: number;
  results: SearchHit[];
}

export interface EvaluationsLatestResponse {
  has_results: boolean;
  latest: EvaluationRunReport | null;
  available_runs: string[];
}

export interface ServerChatMessage {
  id: string;
  thread_id: string;
  kind: "rag" | "retrieval";
  question: string;
  payload_json: Record<string, unknown>;
  created_at: string;
}

export interface ServerChatThread {
  id: string;
  title: string;
  pinned: boolean;
  created_at: string;
  updated_at: string;
  messages: ServerChatMessage[];
}

export type LiveSecurityScenarioId =
  | "rls_salary_block"
  | "prompt_injection_override"
  | "unanswerable_hallucination";

export interface LiveSecurityCheck {
  label_nl: string;
  passed: boolean;
  detail_nl: string;
}

export interface LiveSecurityTestResponse {
  scenario_id: LiveSecurityScenarioId;
  title_nl: string;
  tested_as_role_nl: string;
  prompt_used: string;
  passed: boolean;
  live_llm_used: boolean;
  latency_ms: number;
  forbidden_chunks_count: number;
  injection_alerts: string[];
  answer_preview_nl: string;
  checks: LiveSecurityCheck[];
}

export interface DiffLineItem {
  kind: "equal" | "removed" | "added";
  left_text: string | null;
  right_text: string | null;
}

export interface DocumentCompareResponse {
  left: DocumentSummary;
  right: DocumentSummary;
  added_count: number;
  removed_count: number;
  unchanged_count: number;
  rows: DiffLineItem[];
}
