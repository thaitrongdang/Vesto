/**
 * Strictly typed contracts mirrored 1-to-1 from Vesto FastAPI Pydantic v2 schemas.
 */

export type ServiceStatus = "ok" | "error" | "disabled";

export interface HealthResponse {
  status: "ok" | "degraded";
  version: string;
  environment: string;
  services: {
    postgres: ServiceStatus;
    qdrant: ServiceStatus;
    redis: ServiceStatus;
  };
  last_ohlcv_sync_date: string | null;
  last_news_sync_at: string | null;
}

export type RRGQuadrant = "LEADING" | "IMPROVING" | "WEAKENING" | "LAGGING";

export type RRGTrailPoint =
  | [number, number]
  | { rs_ratio: number; rs_momentum: number; date?: string };

export interface SectorRRGItem {
  icb_sector: string;
  rs_ratio: number;
  rs_momentum: number;
  quadrant: RRGQuadrant | string;
  breadth_above_ma50: number | null;
  trail_5w: RRGTrailPoint[];
}

export interface SectorRRGListResponse {
  snapshot_date: string | null;
  sectors: SectorRRGItem[];
}

export interface ScreenerItem {
  ticker: string;
  exchange: string;
  name: string;
  icb_sector: string;
  is_financial_sector: boolean;
  sector_quadrant: RRGQuadrant | string | null;
  fiscal_year: number | null;
  roe: number | null;
  gross_margin: number | null;
  debt_to_equity: number | null;
  revenue_yoy_growth: number | null;
  red_flags_count: number;
}

export interface ScreenerListResponse {
  total: number;
  limit: number;
  offset: number;
  sector_filter: string | null;
  items: ScreenerItem[];
}

export type TimeframeParam = "1D" | "1W";

export interface ChartCandlePoint {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface PivotPoint {
  trade_date: string;
  price: number;
  kind: "HIGH" | "LOW";
  confirmed: boolean;
}

export interface CycleAnalysis {
  ticker: string;
  as_of_date: string;
  weekly_stage:
    | "STAGE_1_BASE"
    | "STAGE_2_UPTREND"
    | "STAGE_3_TOP"
    | "STAGE_4_DOWNTREND"
    | "INSUFFICIENT_DATA";
  market_structure: "UPTREND_HH_HL" | "DOWNTREND_LH_LL" | "CONSOLIDATION";
  latest_close: number;
  ma30_weekly: number | null;
  ma30_slope_pct: number | null;
  pivots: PivotPoint[];
  nearest_support_pivot: number | null;
  nearest_resistance_pivot: number | null;
}

export interface IchimokuPoint {
  trade_date: string;
  close: number;
  tenkan_sen: number | null;
  kijun_sen: number | null;
  senkou_span_a: number | null;
  senkou_span_b: number | null;
  chikou_span: number | null;
}

export interface IchimokuAnalysis {
  ticker: string;
  as_of_date: string;
  latest_close: number;
  tenkan_sen: number | null;
  kijun_sen: number | null;
  current_kumo_top: number | null;
  current_kumo_bottom: number | null;
  price_vs_kumo: "ABOVE_CLOUD" | "INSIDE_CLOUD" | "BELOW_CLOUD";
  current_kumo_color: "BULLISH_GREEN" | "BEARISH_RED";
  future_kumo_color: "BULLISH_GREEN" | "BEARISH_RED";
  kumo_twist_bullish: boolean;
  tk_signal:
    | "GOLDEN_CROSS"
    | "DEAD_CROSS"
    | "BULLISH_ALIGNED"
    | "BEARISH_ALIGNED"
    | "NEUTRAL";
  chikou_clear: boolean;
  distance_to_kijun_pct: number | null;
  series: IchimokuPoint[];
}

export type VSASignalType =
  | "STOPPING_VOLUME"
  | "NO_SUPPLY"
  | "POCKET_PIVOT_BREAKOUT"
  | "UPTHRUST_DISTRIBUTION"
  | "EFFORT_VS_RESULT_WARN";

export interface VSASignal {
  trade_date: string;
  signal_type: VSASignalType;
  close: number;
  volume: number;
  spread_ratio: number;
  clv: number;
  rvol: number;
}

export interface TradeSetup {
  entry_low: number;
  entry_high: number;
  entry_mid: number;
  stop_loss: number;
  target_1: number;
  target_2: number;
  atr_14: number;
  risk_reward_ratio: number;
  is_valid_risk_reward: boolean;
}

export type ConfluenceRating =
  | "HIGH_CONVICTION_SETUP"
  | "CONSTRUCTIVE_WATCHLIST"
  | "WAIT_FOR_PULLBACK"
  | "SPECULATIVE_TRAP_WARNING"
  | "AVOID_OR_DEFENSIVE";

export interface ChartPayloadResponse {
  ticker: string;
  timeframe: TimeframeParam;
  as_of_date: string;
  sector_quadrant: RRGQuadrant | string | null;
  candles: ChartCandlePoint[];
  cycle: CycleAnalysis;
  ichimoku: IchimokuAnalysis;
  vsa_markers: VSASignal[];
  trade_setup: TradeSetup;
  confluence_rating: ConfluenceRating | string;
  confluence_reasons: string[];
  disclaimer: string;
}

export interface FilingChunkResponse {
  chunk_id: string;
  ticker: string;
  fiscal_year: number;
  report_type: string;
  section_title: string;
  page_number: number;
  content_type: string;
  parser_engine: string;
  context_prefix: string;
  content_markdown: string;
  bbox: number[] | null;
}

export interface DocumentIngestAcceptedResponse {
  status: "accepted";
  ticker: string;
  fiscal_year: number;
  report_type: "AUDITED_ANNUAL" | "QUARTERLY_BCTC" | "SEMI_ANNUAL";
  size_bytes: number;
  sha256: string;
  page_count: number;
}

export interface CriticIssue {
  category?: string;
  severity?: string;
  message?: string;
  claimed_value?: string | number | null;
  expected_value?: string | number | null;
  source_field?: string | null;
}

export interface SSEJobStartedEvent {
  job_id: string;
  thread_id: string;
  trace_id: string;
  ticker: string;
  target_year: number;
  mode: "FULL_REPORT" | "COPILOT_CHAT";
}

export interface SSENodeUpdateEvent {
  job_id: string;
  node: string;
  ticker: string;
  execution_logs: string[];
}

export interface SSECriticAuditEvent {
  job_id: string;
  stage1_passed: boolean;
  critic_passed: boolean;
  retry_count: number;
  stage1_errors_caught: number;
  issues_count: number;
  critic_issues: CriticIssue[];
}

export interface SSEFinalReportEvent {
  job_id: string;
  thread_id: string;
  trace_id: string;
  ticker: string;
  mode: "FULL_REPORT" | "COPILOT_CHAT";
  draft_markdown: string;
  confluence_rating: string | null;
  critic_passed: boolean;
  retry_count: number;
  stage1_errors_caught: number;
  used_citation_ids: string[];
  latency_ms: number;
}

export interface SSEErrorEvent {
  job_id: string;
  code: string;
  message: string;
}

export type DiffChangeType = "NEW_RISK_ADDED" | "TONE_SHIFT" | "RISK_REMOVED";
export type DiffSeverity = "LOW" | "MEDIUM" | "HIGH";

export interface YoYDiffItem {
  change_type: DiffChangeType;
  section_title: string;
  base_chunk_id: string | null;
  compare_chunk_id: string | null;
  base_page: number | null;
  compare_page: number | null;
  old_text: string | null;
  new_text: string | null;
  similarity_score: number;
  severity: DiffSeverity;
  investment_implication: string;
}

export interface YoYDiffReport {
  ticker: string;
  base_year: number;
  compare_year: number;
  from_cache: boolean;
  total_base_chunks: number;
  total_compare_chunks: number;
  items: YoYDiffItem[];
}

export interface PeerCompanySummary {
  ticker: string;
  company_name: string;
  icb_sector: string;
  is_financial_sector: boolean;
  red_flags_count: number;
  high_severity_flags_count: number;
  red_flag_codes: string[];
}

export interface PeerMetricRow {
  metric: string;
  label_vi: string;
  category: "profitability" | "liquidity" | "leverage" | "cash_flow" | "growth";
  unit: "ratio" | "percent" | "times" | "billion_vnd";
  higher_is_better: boolean;
  values: Record<string, number | null>;
  peer_median: number | null;
  leader_ticker: string | null;
  laggard_ticker: string | null;
  spread: number | null;
  primary_delta_vs_median: number | null;
}

export interface PeerComparisonReport {
  primary_ticker: string;
  fiscal_year: number;
  fiscal_period: string;
  is_valid_comparison: boolean;
  same_icb_sector: boolean;
  blocked_reason: string | null;
  warnings: string[];
  peers: PeerCompanySummary[];
  metrics: PeerMetricRow[];
  quantitative_highlights: string[];
}

export interface AblationTierResult {
  tier_id: string;
  tier_name: string;
  faithfulness: number;
  numerical_exact_match: number;
  context_recall: number;
  unanswerable_refusal_rate: number;
  p95_latency_ms: number;
  est_cost_per_query_usd: number;
  stage1_errors_intercepted: number;
}

export interface AblationReport {
  dataset_name: string;
  dataset_version: string;
  total_questions: number;
  mode: string;
  generated_at: string;
  thresholds: {
    faithfulness: number;
    numerical_exact_match: number;
    context_recall: number;
    unanswerable_refusal_rate: number;
    p95_latency_ms: number;
  };
  all_thresholds_passed: boolean;
  tiers: AblationTierResult[];
}

export interface EquityCurvePoint {
  date: string;
  strategy_equity: number;
  vnindex_equity: number;
}

export interface BacktestTradeRecord {
  ticker: string;
  signal_date: string;
  entry_date: string;
  exit_date: string;
  entry_price: number;
  exit_price: number;
  stop_loss: number;
  target_1: number;
  exit_reason: string;
  gross_return_pct: number;
  net_return_pct: number;
  holding_bars: number;
}

export interface TABacktestReport {
  universe: string[];
  start_date: string;
  end_date: string;
  data_source: string;
  round_trip_cost_pct: number;
  settlement_rule: string;
  execution_rule: string;
  total_trades: number;
  win_rate: number;
  avg_win_pct: number;
  avg_loss_pct: number;
  expectancy_pct: number;
  profit_factor: number;
  total_return_pct: number;
  max_drawdown_pct: number;
  benchmark_vnindex_return_pct: number;
  benchmark_vnindex_max_drawdown_pct: number;
  equity_curve: EquityCurvePoint[];
  sample_trades: BacktestTradeRecord[];
  disclaimer: string;
}

export interface DualBenchmarkReportResponse {
  ablation: AblationReport;
  ta_backtest: TABacktestReport | null;
}

export type ActiveTabId = "rrg" | "workstation" | "forensic" | "benchmarks";
