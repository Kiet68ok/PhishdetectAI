export type UserRole = "user" | "admin";
export type UserStatus = "pending" | "active" | "locked" | "disabled";

export interface User {
  has_password?: boolean;
  id: string;
  email: string;
  username: string;
  role: UserRole;
  status: UserStatus;
  created_at: string;
}

export type ScanType = "url" | "email";
export type ResultLabel = "safe" | "suspicious" | "phishing" | "malicious";
export type RiskLevel = "low" | "medium" | "high" | "critical";
export type DetectionMethod = "threat_feed" | "ml" | "cache";
export type ShapStatus = "pending" | "processing" | "completed" | "failed";
export type FeedbackType = "false_positive" | "false_negative";
export type FeedbackStatus = "new" | "reviewed" | "resolved";

export interface ScanResult {
  scan_id: string;
  scan_type: ScanType;
  result_label: ResultLabel;
  confidence_score: number;
  risk_level: RiskLevel;
  detection_method: DetectionMethod;
  model_version: string | null;
  processing_time_ms: number;
  created_at: string;
  shap_status: ShapStatus;
  input_data?: string | null;
  can_feedback: boolean;
  has_feedback?: boolean;
  analysis?: C3Analysis | URLAnalysis | URLNetAnalysis | null;
}

export interface GuestScanView {
  scan_id: string;
  scan_type: ScanType;
  result_label: ResultLabel;
  confidence_score: number;
  risk_level: RiskLevel;
  detection_method: DetectionMethod;
  model_version: string | null;
  processing_time_ms: number;
  created_at: string;
  analysis?: Record<string, unknown> | null;
}

export type C3Model = "c3-ft" | "c3";
export interface EmailEngine {
  provider: "c3";
  default_model: C3Model;
  status: "ready" | "not_configured" | "unavailable";
  message: string;
}
export interface URLEngine {
  provider: "c3_url" | "urlnet";
  default_model: string;
  status: "ready" | "not_configured" | "unavailable";
  message: string;
}
export interface URLAnalysis {
  provider: "c3_url";
  score_kind: "url_channel_score";
  scope: "url_channel";
  threshold: number;
  calibrated: boolean;
  features?: Record<string, number>;
  top_factors?: ShapFactor[];
  base_value?: number;
  note: string;
  model: string;
  url: string;
  is_phishing: boolean;
  risk_score: number;
}
export interface URLNetAnalysis {
  provider: "urlnet";
  score_kind: "logit_margin";
  scope: "url_only";
  calibrated: false;
  fetches_url: false;
  model: "E240" | "C120";
  model_revision: string;
  inference_fingerprint: string;
  url: string;
  flagged: boolean;
  raw_margin: number;
  decision_threshold: number;
  // Display-only sigmoid values. They are deliberately not probabilities.
  risk_score: number;
  threshold: number;
  score_type: "logit1_minus_logit0_not_probability";
  limits: { char_cut: boolean; word_cut: boolean; subword_cut: boolean };
  scheme: string;
  note: string;
}
export interface C3Analysis {
  provider: "c3";
  zone: 0 | 1 | 2;
  label: string;
  score: number;
  p_stage1: number;
  p_stage2: number | null;
  decided_by: string;
  flag_alpha_1pct: boolean;
  "flag_alpha_0.1pct": boolean;
  has_url: boolean;
  has_header: boolean;
  n_urls: number;
  meta: { model: C3Model; ms_total: number; ms_stage1: number; n_stage2: number };
}
export interface C3Explanation {
  channels: Record<string, number>;
  text_terms: { term: string; weight: number }[];
  url_factors: { feature: string; contrib: number }[];
  urls: string[];
}

export interface ShapFactor {
  feature: string;
  shap_value: number;
}

export interface ShapExplanation {
  scan_id: string;
  status: ShapStatus;
  explainer_type: string | null;
  explanation_data: { top_factors?: ShapFactor[]; base_value?: number; served_from_cache?: boolean; c3_explanation?: C3Explanation | null; analysis?: C3Analysis | URLAnalysis | URLNetAnalysis | null } | null;
  error_message: string | null;
  completed_at: string | null;
}

export interface ScanHistoryItem {
  id: string;
  scan_type: ScanType;
  source: string;
  result_label: ResultLabel;
  confidence_score: number;
  risk_level: RiskLevel;
  detection_method: DetectionMethod;
  processing_time_ms: number;
  created_at: string;
  input_preview: string;
  model_version?: string | null;
}

export interface ScanHistoryPage {
  items: ScanHistoryItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface FeedbackItem {
  id: string;
  scan_id: string;
  user_id: string;
  feedback_type: FeedbackType;
  comment: string | null;
  status: FeedbackStatus;
  resolution_note: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface AdminScanDetail {
  id: string;
  user_id: string | null;
  scan_type: ScanType;
  source: string;
  input_data: string;
  result_label: ResultLabel;
  confidence_score: number;
  risk_level: RiskLevel;
  detection_method: DetectionMethod;
  model_version: string | null;
  client_ip: string | null;
  processing_time_ms: number;
  created_at: string;
}

export interface AdminStats {
  verdict_counts?: Record<string, number>;
  method_counts?: Record<string, number>;
  harmful_detected_rate_pct?: number;
  scans_last_24h: number;
  phishing_detected_rate_pct: number;
  cache_hit_ratio_pct: number;
  mean_processing_time_ms: number;
  pending_feedback_count: number;
}

export interface AuditLogItem {
  id: number;
  actor_user_id: string | null;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  outcome: string;
  client_ip: string | null;
  created_at: string;
  metadata_json: Record<string, unknown> | null;
}

export interface ApiError {
  detail: string;
}
