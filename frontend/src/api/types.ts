export type SearchEngine = "google" | "yandex";
export type Device = "desktop" | "mobile";
export type SerpType = "organic";
export type RunKind = "research" | "monitoring";
export type RunStatus = "pending" | "running" | "success" | "partial" | "error";
export type SourceKey = "serpapi" | "keysso" | "semrush" | "llm";
export type SourceRunStatus = "success" | "partial" | "empty" | "error" | "disabled" | "skipped";
export type ServiceName = SourceKey;
export type MissedKeywordSource = "keysso" | "semrush" | "serpapi" | string;
export type MissedKeywordKind = "missed" | "tail" | "gap";
export type RecommendationStatus = "success" | "error";
export type TriggeredBy = "ui" | "mcp" | "schedule";
export type MonitoringKind = "all" | "monitoring";
export type MetaField = "title" | "description" | "h1";

export interface LoginPayload {
  email: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_at: string;
}

export interface Admin {
  email: string;
}

export interface KeyQuery {
  id: number;
  text: string;
  position: number;
  is_main: boolean;
}

export interface RunSummary {
  id: number;
  project_id: number;
  kind: RunKind;
  status: RunStatus;
  query_id: number | null;
  query_text: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  parent_run_id: number | null;
  triggered_by: TriggeredBy;
}

export interface Project {
  id: number;
  name: string;
  description: string;
  region: string | null;
  city: string | null;
  language: string;
  serp_type: SerpType;
  search_engine: SearchEngine;
  device: Device;
  competitor_criteria: string | null;
  site_url: string | null;
  site_domain: string | null;
  extra_features: Record<string, unknown>;
  main_query_id: number | null;
  monitoring_enabled: boolean;
  created_at: string;
  updated_at: string;
  queries: KeyQuery[];
  last_run: RunSummary | null;
  competitors_count: number;
  competitors_ready: boolean;
  warnings: string[];
}

export interface ProjectCreatePayload {
  name: string;
  description?: string;
  queries: string[] | string;
  region?: string | null;
  city?: string | null;
  language?: string;
  serp_type?: SerpType;
  search_engine?: SearchEngine;
  device?: Device;
  competitor_criteria?: string | null;
  site_url?: string | null;
  extra_features?: Record<string, unknown>;
  main_query?: string | null;
  monitoring_enabled?: boolean;
}

export interface ProjectUpdatePayload {
  name?: string | null;
  description?: string | null;
  region?: string | null;
  city?: string | null;
  language?: string | null;
  serp_type?: SerpType | null;
  search_engine?: SearchEngine | null;
  device?: Device | null;
  competitor_criteria?: string | null;
  site_url?: string | null;
  extra_features?: Record<string, unknown> | null;
  monitoring_enabled?: boolean | null;
}

export interface QueriesPayload {
  queries: string[] | string;
}

export interface QueryBulkResult {
  added: KeyQuery[];
  duplicates: string[];
  total: number;
}

export interface QueryUpdatePayload {
  text?: string;
  is_main?: boolean;
}

export type CompetitorSource = "manual" | "serp" | "auto";

export interface Competitor {
  id: number;
  url: string;
  domain: string;
  is_valid: boolean;
  error: string | null;
  source: CompetitorSource;
  score: number | null;
  best_url: string | null;
  discovered_at: string | null;
  created_at: string;
}

export type CandidateStatus = "pending" | "accepted" | "rejected" | "auto_added";
export type DiscoveryStatus = "pending" | "running" | "success" | "partial" | "error";
export type DiscoveryMode = "combined" | "semrush";

export interface DiscoverySourceStatus {
  status: string;
  items?: number;
  error?: string | null;
  [key: string]: unknown;
}

export interface DiscoveryKeywordStats {
  status?: string;
  domains?: number;
  requests?: number;
  candidates?: number;
  added?: number;
  duplicates?: number;
  skipped_limit?: number;
  skipped_invalid?: number;
  remaining?: number;
  added_items?: string[];
  reason?: string | null;
  error?: string | null;
  [key: string]: unknown;
}

export interface DiscoveryStats {
  candidates?: number;
  auto_added?: number;
  suggestions?: number;
  rejected_skipped?: number;
  valid_competitors?: number;
  keywords?: DiscoveryKeywordStats;
  query?: string | null;
  include_keywords?: boolean;
}

export interface CompetitorCandidate {
  id: number;
  project_id: number;
  discovery_id: number;
  domain: string;
  url: string;
  best_url: string | null;
  score: number | null;
  sources: string[];
  signals: Record<string, unknown>;
  reason: string;
  status: CandidateStatus;
  created_at: string;
}

export interface DiscoveryCalibration {
  weights: Record<string, number>;
  threshold: number;
  n_pos: number;
  n_neg: number;
  active: boolean;
}

export interface CompetitorDiscovery {
  id: number;
  project_id: number;
  status: DiscoveryStatus;
  mode: DiscoveryMode;
  error: string | null;
  source_statuses: Record<string, DiscoverySourceStatus>;
  stats: DiscoveryStats;
  calibration?: DiscoveryCalibration | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface CompetitorDiscoveryDetail extends CompetitorDiscovery {
  candidates: CompetitorCandidate[];
}

export interface CompetitorDiscoveryStartPayload {
  mode: DiscoveryMode;
  query: string | null;
  include_keywords: boolean;
}

export interface CandidateIdsPayload {
  candidate_ids: number[];
}

export interface CandidateRejectResult {
  rejected: number;
}

export interface CompetitorInvalid {
  url: string;
  error: string;
}

export interface CompetitorsPayload {
  urls: string[] | string;
}

export interface CompetitorsAddResult {
  added: Competitor[];
  invalid: CompetitorInvalid[];
  duplicates: string[];
  total: number;
}

export interface StartResearchPayload {
  query_id?: number | null;
  query?: string | null;
  force_refresh?: boolean;
}

export interface SourceStatus {
  status: SourceRunStatus;
  error: string | null;
  message: string | null;
  items: number;
  duration_ms: number | null;
  code?: string | null;
}

export type SourceStatuses = Partial<Record<SourceKey, SourceStatus>>;

export interface SerpItem {
  position: number;
  url: string;
  domain: string;
  title: string;
  description: string;
  is_competitor: boolean;
  is_own: boolean;
}

export interface DomainKeyword {
  keyword: string;
  position: number | null;
  volume: number | null;
  url: string | null;
  source: string;
}

export interface CompetitorAnalysis {
  domain: string;
  url: string | null;
  position: number | null;
  in_serp: boolean;
  is_registry: boolean;
  title: string | null;
  description: string | null;
  meta_title: string | null;
  meta_description: string | null;
  h1: string | null;
  meta_error: string | null;
  title_length: number | null;
  description_length: number | null;
  keywords: DomainKeyword[];
  keywords_count: number;
  traffic: number | null;
  title_suggestion: string | null;
  description_suggestion: string | null;
  insight: string | null;
}

export interface CoveredDomain {
  domain: string;
  position: number | null;
}

export interface KeywordUnion {
  keyword: string;
  volume: number | null;
  competitors_count: number;
  best_position: number | null;
  covered_by: CoveredDomain[];
}

export interface MissedKeyword {
  keyword: string;
  volume: number | null;
  source: MissedKeywordSource;
  covered_by: string[];
  kind: MissedKeywordKind;
}

export interface RelatedQueries {
  questions: string[];
  searches: string[];
  suggestions: string[];
  questions_source?: "semrush" | "keysso" | null;
}

export interface CompetitorInsight {
  domain: string;
  strengths: string;
  weaknesses: string;
  take?: string | null;
  avoid?: string | null;
  title_suggestion: string | null;
  description_suggestion: string | null;
}

export interface RecommendationExcludedKeyword {
  keyword: string;
  reason: string;
}

export interface RecommendationKeywordStrategy {
  primary: string;
  secondary: string[];
  long_tail: string[];
  excluded: RecommendationExcludedKeyword[];
}

export interface RecommendationClusterPlanItem {
  cluster_id: string;
  page_type: string;
  target_url_hint: string;
  priority: string;
  rationale: string;
}

export interface ContentPlanSection {
  h2: string;
  points: string[];
}

export interface ContentPlan {
  h1: string;
  sections: ContentPlanSection[];
  lsi: string[];
  notes: string | null;
}

export interface Recommendation {
  id: number;
  status: RecommendationStatus;
  model: string;
  error: string | null;
  title: string | null;
  description: string | null;
  h1: string | null;
  summary: string | null;
  content_plan: ContentPlan | null;
  competitor_insights: CompetitorInsight[];
  error_code?: string | null;
  keyword_strategy?: RecommendationKeywordStrategy | null;
  cluster_plan?: RecommendationClusterPlanItem[];
  quick_wins?: string[];
  opportunity_plan?: RecommendationOpportunityPlanItem[];
  created_at: string;
}

export type RecommendationOpportunityAction = "new_page" | "extend_page" | "faq_block" | "skip";

export interface RecommendationOpportunityPlanItem {
  keyword: string;
  volume: number | null;
  difficulty: number | null;
  action: RecommendationOpportunityAction;
  target_cluster_id: string | null;
  rationale: string;
}

export interface DegradedSource {
  source: SourceKey | string;
  status: string;
  code: string | null;
  error: string | null;
  lost_metrics: string[];
}

export interface Degradation {
  degraded: boolean;
  sources: DegradedSource[];
  lost_metrics: string[];
  notes: string[];
}

export interface RunDetail extends RunSummary {
  params: Record<string, unknown>;
  source_statuses: SourceStatuses;
  degradation?: Degradation;
  serp: SerpItem[];
  competitors_analysis: CompetitorAnalysis[];
  keywords: KeywordUnion[];
  missed_keywords: MissedKeyword[];
  related: RelatedQueries;
  own: CompetitorAnalysis | null;
  recommendation: Recommendation | null;
  recommendations_count: number;
}

export interface RegionGoogle {
  location: string;
  gl: string;
  hl: string;
  google_domain: string;
}

export interface RegionYandex {
  lr: number;
  yandex_domain: string;
  lang: string;
}

export interface Region {
  code: string;
  label: string;
  country: string;
  keysso_base: string;
  semrush_database: string;
  google: RegionGoogle;
  yandex: RegionYandex;
}

export interface DiffSummary {
  improved: number;
  declined: number;
  unchanged: number;
  entered: number;
  left: number;
  meta_changed: number;
  new_keywords: number;
  lost_keywords: number;
}

export interface MonitoringQueryOverview {
  query_id: number;
  text: string;
  is_main: boolean;
  last_run: RunSummary | null;
  own_position: number | null;
  own_position_delta: number | null;
  summary: DiffSummary | null;
}

export interface MonitoringOverview {
  project_id: number;
  enabled: boolean;
  schedule: string;
  timezone: string;
  next_run_at: string | null;
  last_run_at: string | null;
  queries: MonitoringQueryOverview[];
}

export interface MonitoringRunRequest {
  query_ids?: number[] | null;
  force_refresh?: boolean;
}

export interface MonitoringRunSkipped {
  query_id: number;
  reason: "run_in_progress";
  run_id: number | null;
}

export interface MonitoringRunResult {
  runs: RunSummary[];
  skipped: MonitoringRunSkipped[];
}

export interface MonitoringSeriesPoint {
  date: string;
  domain: string;
  avg_position: number | null;
  best_position: number | null;
  visibility: number;
  keywords_count: number;
  traffic: number | null;
  is_own: boolean;
}

export interface MonitoringSeries {
  project_id: number;
  days: number;
  query_id: number | null;
  own_domain: string | null;
  domains: string[];
  points: MonitoringSeriesPoint[];
}

export interface SeriesParams {
  days: number;
  queryId?: number | null;
  limitDomains?: number;
  kind?: MonitoringKind;
}

export interface PositionDiff {
  domain: string;
  url: string | null;
  before: number | null;
  after: number | null;
  delta: number | null;
  is_own: boolean;
  is_competitor: boolean;
}

export interface SerpDiffItem {
  domain: string;
  url: string | null;
  position: number | null;
  title: string | null;
}

export interface MetaChange {
  domain: string;
  url: string | null;
  field: MetaField;
  before: string | null;
  after: string | null;
}

export interface KeywordDiff {
  keyword: string;
  domain: string | null;
  volume: number | null;
  position: number | null;
}

export interface MonitoringDiff {
  run_id: number;
  previous_run_id: number | null;
  query_id: number | null;
  query: string | null;
  created_at: string;
  previous_created_at: string | null;
  baseline: boolean;
  has_changes: boolean;
  summary: DiffSummary;
  positions: PositionDiff[];
  serp_entered: SerpDiffItem[];
  serp_left: SerpDiffItem[];
  meta_changes: MetaChange[];
  new_keywords: KeywordDiff[];
  lost_keywords: KeywordDiff[];
}

export type ServiceStatus = "ok" | "warning" | "error";
export type CheckCode =
  | "auth_failed"
  | "forbidden"
  | "geo_blocked"
  | "quota_exceeded"
  | "unavailable"
  | "invalid_response"
  | "not_configured"
  | "model_not_found";

export interface ServiceCheck {
  service: ServiceName;
  status: ServiceStatus;
  code: CheckCode | null;
  message: string;
  checked_at: string;
  latency_ms: number;
}

export interface ServiceSetting {
  service: ServiceName;
  title: string;
  enabled: boolean;
  configured: boolean;
  has_key: boolean;
  api_key_masked: string | null;
  base_url: string;
  default_base_url: string;
  model: string | null;
  default_model: string | null;
  has_proxy: boolean;
  proxy_url_masked: string | null;
  warning: string | null;
  last_check: ServiceCheck | null;
  updated_at: string | null;
}

export interface ServiceUpdatePayload {
  api_key?: string;
  clear_api_key?: boolean;
  base_url?: string | null;
  model?: string | null;
  proxy_url?: string | null;
  enabled?: boolean;
}

export interface LlmModel {
  id: string;
  name: string;
}

export interface AppSettings {
  retention_days: number;
  has_pages_proxy: boolean;
  pages_proxy_url_masked: string | null;
  competitor_exclude_domains: string[];
  competitor_autoadd_threshold: number;
  competitor_serp_keywords: number;
  competitor_min_sources: number;
  competitor_portal_pagesinindex: number;
  competitor_portal_vis: number;
  provider_spend_limits?: Record<string, number>;
  provider_spend_rates?: Record<string, Record<string, number>>;
  provider_spend_warn_percent?: number;
  timezone: string;
  monitoring_schedule: string;
  updated_at: string | null;
}

export interface AppSettingsUpdate {
  retention_days?: number;
  pages_proxy_url?: string | null;
  competitor_exclude_domains?: string[];
  competitor_autoadd_threshold?: number;
  competitor_serp_keywords?: number;
  competitor_min_sources?: number;
  competitor_portal_pagesinindex?: number;
  competitor_portal_vis?: number;
  provider_spend_limits?: Record<string, number>;
  provider_spend_rates?: Record<string, Record<string, number>>;
  provider_spend_warn_percent?: number;
}

export type ModuleState = "ok" | "paused" | "unconfigured" | "error";
export type ModuleCheckStatus = "ok" | "warning" | "error";
export type ModuleSettingType = "secret" | "url" | "text" | "select" | "number" | "boolean";
export type ModuleCapability =
  | "serp"
  | "demand"
  | "keywords"
  | "competitors"
  | "related"
  | "questions"
  | "llm"
  | "insights";

export interface ModuleSetting {
  key: string;
  label: string;
  type: ModuleSettingType;
  value: unknown;
  masked: string | null;
  default: unknown;
  required: boolean;
  hint: string | null;
  options: string[];
}

export interface Module {
  id: string;
  name: string;
  description: string;
  capabilities: ModuleCapability[];
  priority: number;
  enabled: boolean;
  configured: boolean;
  state: ModuleState;
  settings: ModuleSetting[];
  last_check: ServiceCheck | null;
  cooldown_until: string | null;
}

export interface ModuleList {
  items: Module[];
}

export interface ModuleUpdatePayload {
  enabled?: boolean;
  settings?: Record<string, unknown>;
}

export interface ModuleTestResult {
  status: ModuleCheckStatus;
  message: string;
  latency_ms: number;
}

export type SpendState = "ok" | "warning" | "blocked" | "unlimited";

export interface SpendBreakdown {
  project_id: number | null;
  operation: string | null;
  requests: number;
  credits: number;
  limit?: number | null;
  percent?: number | null;
  state?: SpendState;
}

export interface ProviderSpend {
  provider: string;
  requests: number;
  credits: number;
  limit: number | null;
  percent: number | null;
  state: SpendState;
  by_project: SpendBreakdown[];
  by_operation: SpendBreakdown[];
}

export interface SpendSummary {
  period: string;
  warn_percent: number;
  providers: ProviderSpend[];
}

export interface ValidationIssue {
  field: string;
  message: string;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: unknown;
  };
}

export type AnalysisIntent = "commercial" | "transactional" | "informational" | "navigational";
export type AnalysisPriority = "high" | "medium" | "low";
export type AnalysisGapType = "missing" | "weak" | "strong";
export type AnalysisPageType = "landing" | "service" | "category" | "article" | "faq";

export interface AnalysisKeyword {
  keyword: string;
  volume: number | null;
  difficulty: number | null;
  intent: AnalysisIntent;
  is_long_tail: boolean;
  competitors_count: number;
  coverage: Record<string, number | null>;
  own_position: number | null;
  priority_score: number;
  priority: AnalysisPriority;
  reason: string;
  relevance?: number;
  is_relevant?: boolean;
  topic_fit?: AnalysisTopicFit;
  cpc?: number | null;
  competition?: number | null;
  sources?: string[];
  intents?: string[];
  position_previous?: number | null;
  traffic?: number | null;
  serp_features?: string[];
  trends?: number[];
}

export type AnalysisTopicFit = "core" | "adjacent" | "off";

export type AnalysisExcludedReason =
  | "off_topic"
  | "navigational_brand"
  | "single_competitor_noise"
  | "ambiguous_stem";

export interface AnalysisExcludedKeyword {
  keyword: string;
  volume: number | null;
  reason: AnalysisExcludedReason;
}

export interface AnalysisGap {
  keyword: string;
  volume: number | null;
  gap_type: AnalysisGapType;
  priority_score: number;
  priority: AnalysisPriority;
  own_position: number | null;
  best_competitor_position: number | null;
  competitors_in_top: number;
  covered_by: string[];
  reason: string;
  own_url?: string | null;
  competitor_url?: string | null;
  keyword_difficulty?: number | null;
  intents?: string[];
  source?: "snapshot" | "semrush_gap";
}

export interface AnalysisClusterKeyword {
  keyword: string;
  volume: number | null;
  is_long_tail: boolean;
}

export interface AnalysisCluster {
  id: string;
  name: string;
  main_keyword: string;
  keywords: AnalysisClusterKeyword[];
  total_volume: number;
  dominant_intent: AnalysisIntent;
  avg_priority: number;
  page_type: AnalysisPageType;
  competitors_covering: string[];
  long_tail_keywords: string[];
  target_pages?: AnalysisTargetPage[];
  cannibalization?: AnalysisCannibalization[];
}

export interface AnalysisTargetPage {
  url: string;
  organic_traffic: number | null;
  traffic_percent: number | null;
  intent_breakdown: Record<string, number>;
}

export interface AnalysisCannibalization {
  url: string;
  keywords: string[];
}

export interface AnalysisCoverageRow {
  keyword: string;
  positions: Record<string, number | null>;
}

export interface AnalysisCoverageMatrix {
  keywords: string[];
  domains: string[];
  own_domain: string | null;
  rows: AnalysisCoverageRow[];
}

export interface AnalysisTitleTerm {
  term: string;
  count: number;
}

export interface AnalysisSerpPatterns {
  top_size: number;
  avg_title_length: number | null;
  median_title_length: number | null;
  avg_description_length: number | null;
  median_description_length: number | null;
  frequent_title_terms: AnalysisTitleTerm[];
  commercial_share: number;
  informational_share: number;
  page_types: Record<string, number>;
  keyword_in_title_share: number;
  repeated_domains: string[];
  questions: string[];
  related_searches: string[];
  serp_features?: string[];
  paa_present?: boolean | null;
  ai_overview_present?: boolean | null;
}

export interface AnalysisSummary {
  total_keywords: number;
  gaps_count: number;
  clusters_count: number;
  high_priority_count: number;
  competitors_count: number;
  insights: string[];
  excluded_count?: number;
  excluded_by_reason?: Record<AnalysisExcludedReason, number>;
  untapped_count?: number;
}

export interface RunAnalysis {
  query: string | null;
  own_domain: string | null;
  own_position: number | null;
  competitors: string[];
  keywords: AnalysisKeyword[];
  gaps: AnalysisGap[];
  clusters: AnalysisCluster[];
  coverage_matrix: AnalysisCoverageMatrix;
  serp_patterns: AnalysisSerpPatterns;
  summary: AnalysisSummary;
  excluded_keywords?: AnalysisExcludedKeyword[];
  opportunities?: AnalysisOpportunity[];
  pipeline?: AnalysisPipelineStage[];
  quick_wins?: AnalysisQuickWin[];
}

export interface AnalysisQuickWin {
  keyword: string;
  position: number | null;
  position_previous: number | null;
  url: string | null;
  volume: number | null;
  source: string;
}

export interface AnalysisOpportunity {
  keyword: string;
  volume: number | null;
  relevance: number;
  intent: AnalysisIntent;
  priority: AnalysisPriority;
  priority_score: number;
  sources: string[];
  reason: string;
  difficulty: number | null;
  cpc?: number | null;
  competition?: number | null;
}

export interface AnalysisPipelineStage {
  name: "demand" | "serp" | "competitors" | "final" | string;
  source: string;
  status: "success" | "partial" | "empty" | "error" | string;
  items: number;
  duration_ms: number;
  notes: string | null;
}

export type BriefStatus = "pending" | "success" | "error";

export interface BriefOutlineItem {
  h2: string;
  h3: string[];
  key_points: string[];
  keywords_to_use: string[];
  word_count: number;
}

export interface BriefFaqItem {
  question: string;
  answer_hint: string;
}

export interface BriefCompetitor {
  domain: string;
  position: number | null;
  covers: string;
  weaknesses: string;
  improvement: string;
}

export interface BriefInternalLink {
  anchor: string;
  target_hint: string;
}

export interface BriefPayload {
  target_keyword: string;
  secondary_keywords: string[];
  long_tail_keywords: string[];
  search_intent: AnalysisIntent;
  search_intent_reason: string;
  page_type: AnalysisPageType;
  url_slug: string;
  meta_title: string;
  meta_description: string;
  h1: string;
  outline: BriefOutlineItem[];
  total_word_count: number;
  total_word_count_reason: string;
  entities_and_topics: string[];
  faq: BriefFaqItem[];
  competitor_analysis: BriefCompetitor[];
  differentiation: string[];
  internal_links: BriefInternalLink[];
  media_and_elements: string[];
  eeat_signals: string[];
  schema_markup: string[];
  checklist: string[];
}

export interface ContentBrief {
  id: number;
  run_id: number;
  project_id: number;
  cluster_id: string | null;
  target_keyword: string;
  page_type: AnalysisPageType;
  model: string;
  status: BriefStatus;
  error: string | null;
  error_code: string | null;
  payload: BriefPayload | null;
  created_at: string;
}

export interface ContentBriefCreatePayload {
  cluster_id?: string | null;
  keyword?: string | null;
  page_type?: AnalysisPageType | null;
  model?: string | null;
  target_url?: string | null;
}

export type SemrushSource = "semrush" | "stored";
export type SemrushGapKind = "missing" | "weak" | "strong" | "common";
export type SemrushChangesKind = "keywords" | "pages";
export type SemrushChangeType = "new" | "lost" | "rise" | "fall";

export interface KeywordMetricsRequest {
  query_ids?: number[] | null;
  keywords?: string[] | null;
  month?: string | null;
  refresh?: boolean;
  dry_run?: boolean;
}

export interface KeywordMetric {
  keyword: string;
  month: string | null;
  search_volume: number | null;
  cpc: number | null;
  keyword_difficulty: number | null;
  competitive_density: number | null;
  intents: string[];
  trends: number[];
  serp_features: string[];
}

export interface KeywordMetrics {
  items: KeywordMetric[];
  missing: string[];
  requests: number;
  dry_run: boolean;
  estimated_units: number;
  fetched_at: string | null;
  source: SemrushSource;
  warnings: string[];
  total: number | null;
}

export interface DomainMetric {
  month: string;
  rank: number | null;
  organic_positions: number | null;
  organic_traffic: number | null;
  positions_top3: number | null;
  positions_top4_10: number | null;
  positions_top11_20: number | null;
  new_keywords: number | null;
  lost_keywords: number | null;
  branded_traffic: number | null;
}

export interface DomainOverview {
  domain: string;
  latest: DomainMetric | null;
  history: DomainMetric[];
  fetched_at: string | null;
  source: SemrushSource;
  warnings: string[];
  total: number | null;
}

export interface DomainBacklinks {
  domain: string;
  score: number | null;
  backlinks_count: number | null;
  domains_count: number | null;
  follows: number | null;
  nofollows: number | null;
  new_backlinks: number | null;
  lost_backlinks: number | null;
  fetched_at: string | null;
  source: SemrushSource;
  warnings: string[];
}

export interface SerpResult {
  position: number;
  domain: string;
  url: string | null;
  traffic: number | null;
  keyword_serp_features: string[];
  serp_feature: string | null;
}

export interface SerpFeatures {
  keyword: string;
  month: string | null;
  results: SerpResult[];
  paa_present: boolean;
  ai_overview_present: boolean;
  fetched_at: string | null;
  source: SemrushSource;
  warnings: string[];
  total: number | null;
}

export interface KeywordGapItem {
  keyword: string;
  gap_type: SemrushGapKind;
  competitor_position: number | null;
  own_position: number | null;
  competitor_url: string | null;
  own_url: string | null;
  volume: number | null;
  keyword_difficulty: number | null;
  intents: string[];
}

export interface KeywordGap {
  competitor: string;
  own_domain: string;
  gap_type: SemrushGapKind;
  month: string;
  limit: number;
  offset: number;
  dry_run: boolean;
  estimated_units: number | null;
  items: KeywordGapItem[];
  fetched_at: string | null;
  source: SemrushSource;
  warnings: string[];
  total: number | null;
}

export interface DomainPage {
  url: string;
  organic_positions: number | null;
  organic_traffic: number | null;
  traffic_percent: number | null;
  intent_breakdown: Record<string, number>;
}

export interface DomainPages {
  domain: string;
  month: string;
  limit: number;
  offset: number;
  items: DomainPage[];
  fetched_at: string | null;
  source: SemrushSource;
  warnings: string[];
  total: number | null;
}

export interface UrlKeyword {
  keyword: string;
  position: number | null;
  position_previous: number | null;
  volume: number | null;
  keyword_difficulty: number | null;
  intents: string[];
  traffic: number | null;
  url: string | null;
}

export interface UrlKeywords {
  url: string;
  month: string;
  limit: number;
  offset: number;
  items: UrlKeyword[];
  fetched_at: string | null;
  source: SemrushSource;
  warnings: string[];
  total: number | null;
}

export interface PositionChange {
  keyword: string | null;
  url: string | null;
  position: number | null;
  position_previous: number | null;
  change: SemrushChangeType;
}

export interface PositionChangeSummary {
  new: number;
  lost: number;
  rise: number;
  fall: number;
}

export interface PositionChanges {
  kind: SemrushChangesKind;
  domain: string;
  change: SemrushChangeType | null;
  month: string;
  limit: number;
  offset: number;
  items: PositionChange[];
  summary: PositionChangeSummary;
  fetched_at: string | null;
  source: SemrushSource;
  warnings: string[];
  total: number | null;
}
