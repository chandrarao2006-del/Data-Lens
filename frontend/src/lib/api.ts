export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

export interface HealthStatus {
  status: "ok" | "degraded";
  app_name: string;
  environment: string;
  ai_mode: "gemini" | "builtin";
  gemini_model: string;
  duckdb_version: string;
  session_ttl_minutes: number;
}

export interface SessionInfo {
  session_id: string;
  created_at: string;
  expires_at: string;
  is_saved: boolean;
  table_count?: number;
}

export interface AuditMetadata {
  session_id: string;
  table_id?: string | null;
  rows_used: number;
  total_rows: number;
  filters_applied: Record<string, unknown>;
  columns_used: string[];
  calculation_description: string;
  is_demo_data: boolean;
}

export interface DateAmbiguityInfo {
  column_name: string;
  sample_values: string[];
  suggested_order: "DMY" | "MDY";
}

export interface InspectedSourceItem {
  item_id: string;
  filename: string;
  size_bytes: number;
  detected_format: string;
  encoding?: string | null;
  delimiter?: string | null;
  sheets: string[];
  archive_files: string[];
  suggested_header_row: number;
  date_ambiguities: DateAmbiguityInfo[];
  warnings: string[];
}

export interface InspectUploadResponse {
  session_id: string;
  staged_upload_id: string;
  items: InspectedSourceItem[];
}

export interface CommitItemOption {
  item_id: string;
  selected_sheets?: string[];
  load_sheets_separately?: boolean;
  selected_archive_files?: string[];
  header_row?: number | null;
  date_order?: "auto" | "DMY" | "MDY";
}

export interface CommitUploadRequest {
  staged_upload_id: string;
  options: CommitItemOption[];
}

export interface ChangeLogEntry {
  entry_id: string;
  timestamp: string;
  action: string;
  description: string;
  column?: string | null;
  reversible: boolean;
  snapshot_version: number;
}

export interface ColumnBasicInfo {
  name: string;
  normalized_name: string;
  dtype: string;
  physical_type_hint?: string | null;
  missing_count: number;
  unique_count: number;
}

export interface LoadedTableSummary {
  table_id: string;
  display_name: string;
  source_filename: string;
  source_format: string;
  row_count: number;
  column_count: number;
  columns: ColumnBasicInfo[];
  preview_rows: Record<string, unknown>[];
  changelog: ChangeLogEntry[];
  warnings: string[];
  is_demo_data: boolean;
  created_at: string;
}

export interface CommitUploadResponse {
  tables: LoadedTableSummary[];
  meta: AuditMetadata;
}

export interface SessionTablesResponse {
  tables: LoadedTableSummary[];
  meta: AuditMetadata;
}

export type PhysicalType =
  | "integer"
  | "float"
  | "currency"
  | "percentage"
  | "boolean"
  | "datetime"
  | "category"
  | "text"
  | "identifier"
  | "geography"
  | "contact"
  | "empty";

export type SemanticRole =
  | "date"
  | "entity_id"
  | "transaction_id"
  | "measure"
  | "revenue"
  | "cost"
  | "profit"
  | "price"
  | "quantity"
  | "discount"
  | "dimension"
  | "category"
  | "geography"
  | "status"
  | "rating"
  | "duration"
  | "target"
  | "text_note";

export type DatasetDomain =
  | "ecommerce_retail"
  | "finance_accounting"
  | "hr_workforce"
  | "healthcare"
  | "education"
  | "marketing_web"
  | "operations_logistics"
  | "iot_sensor"
  | "survey_feedback"
  | "generic";

export interface TopValueItem {
  value: string;
  count: number;
  share: number;
}

export interface ColumnProfile {
  name: string;
  normalized_name: string;
  physical_type: PhysicalType;
  semantic_role: SemanticRole;
  role_confidence: number;
  user_overridden: boolean;
  missing_count: number;
  missing_pct: number;
  unique_count: number;
  is_empty: boolean;
  is_high_cardinality: boolean;
  min_value?: number | null;
  max_value?: number | null;
  mean?: number | null;
  median?: number | null;
  std?: number | null;
  q1?: number | null;
  q3?: number | null;
  iqr_outlier_count: number;
  zscore_outlier_count: number;
  date_min?: string | null;
  date_max?: string | null;
  top_values: TopValueItem[];
}

export interface QualityIssue {
  severity: "info" | "warning" | "critical";
  category: "completeness" | "uniqueness" | "validity" | "consistency";
  column?: string | null;
  message: string;
}

export interface QualityBreakdown {
  overall_score: number;
  grade: "Excellent" | "Good" | "Fair" | "Needs Attention";
  completeness_score: number;
  uniqueness_score: number;
  validity_score: number;
  consistency_score: number;
  weights: Record<string, number>;
  formula_description: string;
  duplicate_rows: number;
  empty_columns: string[];
  outlier_columns: string[];
  issues: QualityIssue[];
}

export interface DomainDetection {
  domain: DatasetDomain;
  label: string;
  confidence: number;
  user_overridden: boolean;
  matched_signals: string[];
}

export interface CapabilityItem {
  module_id: string;
  tier: "tier_1" | "tier_2" | "tier_3" | "domain" | "ml";
  label: string;
  enabled: boolean;
  requires: string[];
  missing_roles: string[];
  reason: string;
}

export interface CapabilityMatrix {
  tier_1_ready: boolean;
  tier_2_ready: boolean;
  tier_3_ready: boolean;
  summary_highlights: string[];
  modules: CapabilityItem[];
}

export interface TableProfileResponse {
  table_id: string;
  display_name: string;
  row_count: number;
  column_count: number;
  is_demo_data: boolean;
  domain: DomainDetection;
  quality: QualityBreakdown;
  capabilities: CapabilityMatrix;
  columns: ColumnProfile[];
  meta: AuditMetadata;
}

export interface MappingUpdateRequest {
  domain_override?: DatasetDomain | null;
  column_overrides: Array<{
    column_name: string;
    physical_type?: PhysicalType | null;
    semantic_role?: SemanticRole | null;
  }>;
}

export type CleaningActionType =
  | "remove_duplicates"
  | "handle_missing"
  | "convert_type"
  | "rename_column"
  | "drop_columns"
  | "treat_outliers";

export interface CleaningActionRequest {
  action: CleaningActionType;
  columns?: string[];
  missing_strategy?: "drop_rows" | "fill_mean" | "fill_median" | "fill_mode" | "fill_value";
  fill_value?: unknown;
  target_type?: "integer" | "float" | "datetime" | "category" | "text" | "boolean";
  new_name?: string;
  outlier_strategy?: "cap_iqr" | "remove_iqr";
}

export interface CleaningPreviewResponse {
  table_id: string;
  action: CleaningActionType;
  rows_before: number;
  rows_after: number;
  columns_before: number;
  columns_after: number;
  rows_affected: number;
  description: string;
  warnings: string[];
  preview_rows: Record<string, unknown>[];
}

export interface CleaningApplyResponse {
  table: LoadedTableSummary;
  snapshot_version: number;
  meta: AuditMetadata;
}

export interface CleaningUndoResponse {
  table: LoadedTableSummary;
  reverted_action: string;
  meta: AuditMetadata;
}

export type CardinalityType = "1:1" | "1:N" | "N:1" | "N:M";

export interface TableGrainInfo {
  table_id: string;
  display_name: string;
  row_count: number;
  unique_key_candidates: string[];
  grain_description: string;
}

export interface RelationshipCandidate {
  relationship_id: string;
  left_table_id: string;
  left_table_name: string;
  left_key: string;
  right_table_id: string;
  right_table_name: string;
  right_key: string;
  cardinality: CardinalityType;
  left_distinct_keys: number;
  right_distinct_keys: number;
  exact_overlap_keys: number;
  overlap_ratio: number;
  confidence: number;
  recommended_pre_aggregate: boolean;
  pre_aggregate_reason: string;
}

export interface RelationshipsInspectResponse {
  tables: TableGrainInfo[];
  relationships: RelationshipCandidate[];
  meta: AuditMetadata;
}

export interface JoinPlanRequest {
  left_table_id: string;
  right_table_id: string;
  left_key: string;
  right_key: string;
  join_type: "left" | "inner";
  pre_aggregate_many: boolean;
  output_table_name?: string;
}

export interface MeasureAuditEntry {
  column: string;
  source_table: string;
  sum_before: number;
  sum_after: number;
  difference: number;
  conserved: boolean;
}

export interface JoinExecuteResponse {
  joined_table: LoadedTableSummary;
  cardinality_detected: CardinalityType;
  pre_aggregated_right: boolean;
  measure_audit: MeasureAuditEntry[];
  audit_passed: boolean;
  warnings: string[];
  meta: AuditMetadata;
}

export interface GlobalFilterSpec {
  date_column?: string | null;
  date_start?: string | null;
  date_end?: string | null;
  categorical_filters?: Record<string, string[]>;
}

export interface DateBounds {
  column: string;
  min_date: string;
  max_date: string;
}

export interface FilterFacet {
  column: string;
  values: string[];
  total_distinct: number;
}

export interface KPICardData {
  kpi_id: string;
  label: string;
  value?: number | null;
  formatted_value: string;
  format_hint: "integer" | "float" | "currency" | "percentage";
  required_roles: string[];
  columns_used: string[];
  rows_used: number;
  calculation_description: string;
}

export interface LockedFeatureNotice {
  feature_id: string;
  label: string;
  required_roles: string[];
  reason: string;
}

export interface OverviewChartData {
  chart_id: string;
  title: string;
  chart_type: "line" | "bar";
  x_key: string;
  y_key: string;
  x_label: string;
  y_label: string;
  y_format_hint: "integer" | "float" | "currency" | "percentage";
  data: Array<Record<string, string | number>>;
  columns_used: string[];
  rows_used: number;
  calculation_description: string;
}

export interface OverviewAnalyticsResponse {
  table_id: string;
  display_name: string;
  domain_code: string;
  domain_label: string;
  rows_matched: number;
  total_rows: number;
  empty_state_reason?: string | null;
  date_bounds?: DateBounds | null;
  filter_facets: FilterFacet[];
  kpis: KPICardData[];
  locked_features: LockedFeatureNotice[];
  charts: OverviewChartData[];
  meta: AuditMetadata;
}

export type AggregationType =
  | "sum"
  | "avg"
  | "count"
  | "count_distinct"
  | "min"
  | "max"
  | "median";

export type TimeGrainType = "day" | "week" | "month" | "quarter" | "year";

export interface ExplorerQueryRequest {
  mode: "raw" | "group_by" | "pivot";
  filters?: GlobalFilterSpec;
  search?: string | null;
  page?: number;
  page_size?: number;
  sort_by?: string | null;
  sort_dir?: "asc" | "desc";
  group_by?: string[];
  pivot_column?: string | null;
  metric_column?: string | null;
  aggregation?: AggregationType;
  time_grain?: TimeGrainType | null;
  limit?: number;
}

export interface ExplorerQueryResponse {
  mode: "raw" | "group_by" | "pivot";
  columns: string[];
  rows: Array<Record<string, unknown>>;
  total_rows: number;
  page: number;
  page_size: number;
  meta: AuditMetadata;
}

export interface NumericDistribution {
  column: string;
  min_value: number;
  q1: number;
  median: number;
  q3: number;
  max_value: number;
  bins: Array<{ bin_label: string; count: number }>;
}

export interface CorrelationMatrixResponse {
  numeric_columns: string[];
  matrix: Record<string, Record<string, number | null>>;
  distributions: NumericDistribution[];
  meta: AuditMetadata;
}

export interface ParetoItem {
  label: string;
  value: number;
  share_pct: number;
  cumulative_pct: number;
  in_top_80: boolean;
}

export interface DriverContribution {
  dimension: string;
  segment: string;
  previous_value: number;
  current_value: number;
  delta: number;
  statement: string;
}

export interface PeriodCompareResponse {
  available: boolean;
  unavailable_reason?: string | null;
  required_roles: string[];
  date_column?: string | null;
  metric_column?: string | null;
  grain: TimeGrainType;
  available_periods: string[];
  current_period?: string | null;
  previous_period?: string | null;
  current_value?: number | null;
  previous_value?: number | null;
  absolute_diff?: number | null;
  pct_change?: number | null;
  pct_change_note: string;
  pareto_dimension?: string | null;
  pareto_items: ParetoItem[];
  pareto_top_count: number;
  pareto_top_share_pct: number;
  drivers: DriverContribution[];
  meta: AuditMetadata;
}

export interface InsightCard {
  insight_id: string;
  category: string;
  title: string;
  supporting_numbers: Record<string, unknown>;
  explanation: string;
  business_implication: string;
  suggested_action: string;
  evidence_note: string;
  confidence: "high" | "medium" | "low";
  required_roles: string[];
}

export interface SkippedInsightRule {
  rule_id: string;
  label: string;
  required_roles: string[];
  reason: string;
}

export interface InsightsResponse {
  insights: InsightCard[];
  skipped_rules: SkippedInsightRule[];
  meta: AuditMetadata;
}

export interface QueryPlanFilter {
  column: string;
  operator: "eq" | "neq" | "gt" | "gte" | "lt" | "lte" | "in" | "contains";
  value: unknown;
}

export interface QueryPlan {
  intent: string;
  metric_column?: string | null;
  aggregation: "sum" | "avg" | "count" | "min" | "max";
  group_by?: string | null;
  date_column?: string | null;
  time_grain: TimeGrainType;
  filters: QueryPlanFilter[];
  sort_dir: "asc" | "desc";
  limit: number;
  sql_override?: string | null;
  chart_type: "none" | "bar" | "line" | "table";
  explanation: string;
  required_roles: string[];
}

export interface SuggestedQuestion {
  question: string;
  category: string;
}

export interface SuggestionsResponse {
  session_id: string;
  table_id: string;
  mode: "gemini" | "builtin";
  ai_label: "AI mode" | "Built-in mode";
  suggestions: SuggestedQuestion[];
}

export interface AuthMethodAttempt {
  method: string;
  ok: boolean;
  reason: string;
  http_status?: number | null;
  error_code?: string | null;
  error_message?: string | null;
}

export interface AssistantStatusResponse {
  mode: "ai" | "basic";
  model: string;
  reason: string;
  http_status?: number | null;
  error_code?: string | null;
  error_message?: string | null;
  auth_method_tried?: string | null;
  key_prefix_kind: "AQ." | "AIza" | "other";
  attempts?: AuthMethodAttempt[];
}

export interface AskResponse {
  session_id: string;
  table_id: string;
  conversation_id: string;
  question: string;
  mode: "gemini" | "builtin";
  ai_label: "AI mode" | "Built-in mode";
  answer: string;
  query_plan: QueryPlan;
  sql_executed: string;
  chart_type: "none" | "bar" | "line" | "table";
  columns: string[];
  rows: Record<string, unknown>[];
  available: boolean;
  unavailable_reason?: string | null;
  required_roles: string[];
  matched_note?: string | null;
  alternative_columns?: string[];
  fallback_notice?: string | null;
  follow_up_context: Record<string, unknown>;
  meta: AuditMetadata;
}

export type ForecastFrequency = "D" | "W" | "M";

export interface ForecastPoint {
  period: string;
  actual?: number | null;
  forecast?: number | null;
  lower_95?: number | null;
  upper_95?: number | null;
  is_holdout: boolean;
}

export interface ModelMetricResult {
  model_name: string;
  mae: number;
  rmse: number;
  smape: number;
  safe_mape?: number | null;
  mape_note: string;
  folds_evaluated: number;
  is_champion: boolean;
}

export interface SkippedForecastModel {
  model_name: string;
  reason: string;
  min_required_periods: number;
  actual_periods: number;
}

export interface DecompositionPoint {
  period: string;
  observed: number;
  trend?: number | null;
  seasonal?: number | null;
  residual?: number | null;
}

export interface ForecastResponse {
  available: boolean;
  unavailable_reason?: string | null;
  required_roles: string[];
  date_column?: string | null;
  metric_column?: string | null;
  frequency: ForecastFrequency;
  history_periods: number;
  eval_split_index: number;
  leakage_check_note: string;
  champion_model?: string | null;
  trend_note?: string | null;
  model_metrics: ModelMetricResult[];
  skipped_models: SkippedForecastModel[];
  series: ForecastPoint[];
  decomposition: DecompositionPoint[];
  disclaimer: string;
  meta: AuditMetadata;
}

export interface CohortCell {
  cohort: string;
  period_offset: number;
  active_entities: number;
  cohort_size: number;
  retention_rate: number;
}

export interface RfmSegmentSummary {
  segment: string;
  entity_count: number;
  share_pct: number;
  avg_recency_days: number;
  avg_frequency: number;
  avg_monetary: number;
}

export interface EntitySampleRow {
  entity_id: string;
  recency_days?: number | null;
  frequency: number;
  monetary?: number | null;
  rfm_segment?: string | null;
}

export interface EntityOverviewResponse {
  available: boolean;
  unavailable_reason?: string | null;
  required_roles: string[];
  entity_column?: string | null;
  date_column?: string | null;
  metric_column?: string | null;
  reference_max_date?: string | null;
  total_entities: number;
  repeat_entities: number;
  one_time_entities: number;
  repeat_rate: number;
  cohort_available: boolean;
  cohort_unavailable_reason?: string | null;
  cohort_cells: CohortCell[];
  rfm_available: boolean;
  rfm_unavailable_reason?: string | null;
  rfm_segments: RfmSegmentSummary[];
  top_entities: EntitySampleRow[];
  meta: AuditMetadata;
}

export interface ClusterProfile {
  cluster_id: number;
  size: number;
  share_pct: number;
  centroid_means: Record<string, number>;
}

export interface ClusterPoint {
  pc1: number;
  pc2: number;
  cluster_id: number;
  label: string;
}

export interface ClusterResponse {
  available: boolean;
  unavailable_reason?: string | null;
  required_roles: string[];
  features_used: string[];
  chosen_k: number;
  silhouette_score: number;
  pca_explained_variance: number[];
  profiles: ClusterProfile[];
  points: ClusterPoint[];
  meta: AuditMetadata;
}

export interface FeatureImportanceItem {
  feature: string;
  importance: number;
}

export interface SupervisedResponse {
  available: boolean;
  unavailable_reason?: string | null;
  target_column: string;
  task_type: "classification" | "regression";
  model_name: string;
  train_rows: number;
  test_rows: number;
  metrics: Record<string, number>;
  feature_importances: FeatureImportanceItem[];
  leakage_warnings: string[];
  disclaimer: string;
  meta: AuditMetadata;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  sessionId?: string | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (sessionId) {
    headers.set("X-Session-Id", sessionId);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const payload = await response.json();
      message = payload?.error?.message || payload?.detail || message;
    } catch {
      // Ignore JSON parse failures on non-JSON error responses
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

export function getHealth(): Promise<HealthStatus> {
  return apiFetch<HealthStatus>("/api/v1/health");
}

export function getAssistantStatus(): Promise<AssistantStatusResponse> {
  return apiFetch<AssistantStatusResponse>("/api/v1/assistant/status");
}

export function createSession(): Promise<SessionInfo> {
  return apiFetch<SessionInfo>("/api/v1/sessions", { method: "POST" });
}

export function getCurrentSession(sessionId?: string | null): Promise<SessionInfo> {
  return apiFetch<SessionInfo>("/api/v1/sessions/current", {}, sessionId);
}

export function deleteSession(
  sessionId: string
): Promise<{ deleted: boolean; session_id: string }> {
  return apiFetch<{ deleted: boolean; session_id: string }>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" },
    sessionId
  );
}

export function saveSession(
  sessionId: string
): Promise<{ saved: boolean; session_id: string }> {
  return apiFetch<{ saved: boolean; session_id: string }>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/save`,
    { method: "POST" },
    sessionId
  );
}

export function getSessionTables(sessionId: string): Promise<SessionTablesResponse> {
  return apiFetch<SessionTablesResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables`,
    {},
    sessionId
  );
}

export function deleteSessionTable(
  sessionId: string,
  tableId: string
): Promise<{ deleted: boolean; session_id: string; table_id: string }> {
  return apiFetch(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}`,
    { method: "DELETE" },
    sessionId
  );
}

export function inspectUploads(
  files: File[],
  sessionId: string
): Promise<InspectUploadResponse> {
  const formData = new FormData();
  for (const file of files) {
    formData.append("files", file);
  }
  return apiFetch<InspectUploadResponse>(
    "/api/v1/upload/inspect",
    { method: "POST", body: formData },
    sessionId
  );
}

export function commitUploads(
  payload: CommitUploadRequest,
  sessionId: string
): Promise<CommitUploadResponse> {
  return apiFetch<CommitUploadResponse>(
    "/api/v1/upload/commit",
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export function getTableProfile(
  sessionId: string,
  tableId: string
): Promise<TableProfileResponse> {
  return apiFetch<TableProfileResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/profile`,
    {},
    sessionId
  );
}

export function updateTableMapping(
  sessionId: string,
  tableId: string,
  payload: MappingUpdateRequest
): Promise<TableProfileResponse> {
  return apiFetch<TableProfileResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/mapping`,
    { method: "PATCH", body: JSON.stringify(payload) },
    sessionId
  );
}

export function previewCleaning(
  sessionId: string,
  tableId: string,
  payload: CleaningActionRequest
): Promise<CleaningPreviewResponse> {
  return apiFetch<CleaningPreviewResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/clean/preview`,
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export function applyCleaning(
  sessionId: string,
  tableId: string,
  payload: CleaningActionRequest
): Promise<CleaningApplyResponse> {
  return apiFetch<CleaningApplyResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/clean/apply`,
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export function undoCleaning(
  sessionId: string,
  tableId: string
): Promise<CleaningUndoResponse> {
  return apiFetch<CleaningUndoResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/clean/undo`,
    { method: "POST" },
    sessionId
  );
}

export function getRelationships(
  sessionId: string
): Promise<RelationshipsInspectResponse> {
  return apiFetch<RelationshipsInspectResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/relationships`,
    {},
    sessionId
  );
}

export function executeJoin(
  sessionId: string,
  payload: JoinPlanRequest
): Promise<JoinExecuteResponse> {
  return apiFetch<JoinExecuteResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/relationships/join`,
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export function getOverviewAnalytics(
  sessionId: string,
  tableId: string,
  filters: GlobalFilterSpec
): Promise<OverviewAnalyticsResponse> {
  return apiFetch<OverviewAnalyticsResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/overview`,
    { method: "POST", body: JSON.stringify(filters) },
    sessionId
  );
}

export function queryExplorer(
  sessionId: string,
  tableId: string,
  payload: ExplorerQueryRequest
): Promise<ExplorerQueryResponse> {
  return apiFetch<ExplorerQueryResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/query`,
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export function getCorrelations(
  sessionId: string,
  tableId: string,
  filters: GlobalFilterSpec = {}
): Promise<CorrelationMatrixResponse> {
  return apiFetch<CorrelationMatrixResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/correlations`,
    { method: "POST", body: JSON.stringify(filters) },
    sessionId
  );
}

export async function exportQueryCsv(
  sessionId: string,
  tableId: string,
  query: ExplorerQueryRequest,
  exportAllFiltered = true
): Promise<string> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/export/csv`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Session-Id": sessionId,
      },
      credentials: "include",
      body: JSON.stringify({ query, export_all_filtered: exportAllFiltered }),
    }
  );
  if (!response.ok) {
    throw new Error(`CSV export failed (${response.status})`);
  }
  return response.text();
}

export function comparePeriods(
  sessionId: string,
  tableId: string,
  payload: {
    date_column?: string | null;
    metric_column?: string | null;
    aggregation?: "sum" | "avg" | "count";
    grain?: TimeGrainType;
    current_period?: string | null;
    previous_period?: string | null;
    filters?: GlobalFilterSpec;
  }
): Promise<PeriodCompareResponse> {
  return apiFetch<PeriodCompareResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/compare`,
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export function getSmartInsights(
  sessionId: string,
  tableId: string,
  filters: GlobalFilterSpec = {}
): Promise<InsightsResponse> {
  return apiFetch<InsightsResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/insights`,
    { method: "POST", body: JSON.stringify({ filters }) },
    sessionId
  );
}

export function getAssistantSuggestions(
  sessionId: string,
  tableId: string
): Promise<SuggestionsResponse> {
  return apiFetch<SuggestionsResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/assistant/suggestions`,
    {},
    sessionId
  );
}

export function askAssistant(
  sessionId: string,
  tableId: string,
  payload: {
    question: string;
    filters?: GlobalFilterSpec;
    conversation_id?: string | null;
  }
): Promise<AskResponse> {
  return apiFetch<AskResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/assistant/ask`,
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export function runForecast(
  sessionId: string,
  tableId: string,
  payload: {
    date_column?: string | null;
    metric_column?: string | null;
    frequency?: ForecastFrequency;
    horizon?: number;
    filters?: GlobalFilterSpec;
  }
): Promise<ForecastResponse> {
  return apiFetch<ForecastResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/forecast`,
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export function getEntityOverview(
  sessionId: string,
  tableId: string,
  payload: {
    entity_column?: string | null;
    date_column?: string | null;
    metric_column?: string | null;
    filters?: GlobalFilterSpec;
  } = {}
): Promise<EntityOverviewResponse> {
  return apiFetch<EntityOverviewResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/entities/overview`,
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export function runClustering(
  sessionId: string,
  tableId: string,
  payload: {
    feature_columns?: string[] | null;
    n_clusters?: number | null;
    filters?: GlobalFilterSpec;
  } = {}
): Promise<ClusterResponse> {
  return apiFetch<ClusterResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/ml/cluster`,
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export function runSupervisedBaseline(
  sessionId: string,
  tableId: string,
  payload: {
    target_column: string;
    feature_columns?: string[] | null;
    test_size?: number;
    filters?: GlobalFilterSpec;
  }
): Promise<SupervisedResponse> {
  return apiFetch<SupervisedResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/ml/supervised`,
    { method: "POST", body: JSON.stringify(payload) },
    sessionId
  );
}

export async function downloadPdfReport(
  sessionId: string,
  tableId: string,
  payload: {
    include_insights?: boolean;
    include_forecast?: boolean;
    forecast_frequency?: ForecastFrequency;
    forecast_horizon?: number;
    filters?: GlobalFilterSpec;
  }
): Promise<Blob> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/reports/pdf`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Session-Id": sessionId,
      },
      credentials: "include",
      body: JSON.stringify(payload),
    }
  );
  if (!response.ok) {
    throw new Error(`PDF export failed (${response.status})`);
  }
  return response.blob();
}

export async function downloadSanitizedCsv(
  sessionId: string,
  tableId: string,
  filters: GlobalFilterSpec = {}
): Promise<Blob> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/sessions/${encodeURIComponent(sessionId)}/tables/${encodeURIComponent(tableId)}/reports/csv`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Session-Id": sessionId,
      },
      credentials: "include",
      body: JSON.stringify(filters),
    }
  );
  if (!response.ok) {
    throw new Error(`CSV export failed (${response.status})`);
  }
  return response.blob();
}

export interface DemoPresetInfo {
  preset_id: string;
  title: string;
  description: string;
  domain_hint: string;
  table_count: number;
  data_source_label: "Demo data" | "Synthetic demo data";
  is_demo_data: boolean;
}

export function listDemoPresets(): Promise<DemoPresetInfo[]> {
  return apiFetch<DemoPresetInfo[]>("/api/v1/presets");
}

export function loadDemoPreset(
  sessionId: string,
  presetId: string
): Promise<CommitUploadResponse> {
  return apiFetch<CommitUploadResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/presets/${encodeURIComponent(presetId)}`,
    { method: "POST" },
    sessionId
  );
}
