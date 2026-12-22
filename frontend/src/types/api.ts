export type ProfileStatus =
  | "dataset_missing"
  | "untrained"
  | "training"
  | "artifact_missing"
  | "ready_limited"
  | "ready";

export interface ProductProfile {
  id: number;
  slug: string;
  name: string;
  description: string;
  source_kind: string;
  category: string;
  dataset_path: string;
  dataset_present: boolean;
  backbone: string;
  layers: string;
  image_size: number;
  coreset_ratio: number;
  min_defect_area: number;
  is_builtin: boolean;
  archived: boolean;
  created_at: string;
  status: ProfileStatus;
  status_reason: string;
  inspectable: boolean;
  active_model_id: number | null;
  model_count: number;
  test_auroc: number | null;
  test_f1: number | null;
  trained_at: string | null;
}

export type Verdict = "PASS" | "FAIL" | "REVIEW" | "OUT_OF_SCOPE";
export type FlagSeverity = "info" | "warning" | "blocking";
export type EngineMode = "patchcore" | "demo";
export type ArtifactKind = "original" | "heatmap" | "overlay" | "mask";

export interface Flag {
  code: string;
  message: string;
  severity: FlagSeverity;
}

export interface Defect {
  id?: number;
  x: number;
  y: number;
  w: number;
  h: number;
  area_px: number;
  confidence: number;
}

export interface Inspection {
  id: number;
  created_at: string;
  filename: string;
  anomaly_score: number;
  normalized_score: number;
  image_threshold: number;
  normalized_threshold: number;
  pixel_threshold: number;
  verdict: Verdict;
  latency_ms: number;
  image_w: number;
  image_h: number;
  defect_count: number;
  defect_area_px: number;
  defect_area_ratio: number;
  engine: EngineMode;
  profile_id: number | null;
  model_id: number | null;
  source_w: number;
  source_h: number;
  cropped: boolean;
  flags: Flag[];
  defects: Defect[];
}

export interface InspectionList {
  items: Inspection[];
  total: number;
  limit: number;
  offset: number;
}

export interface Summary {
  total: number;
  passed: number;
  failed: number;
  review: number;
  out_of_scope: number;
  inspected: number;
  pass_rate: number;
  avg_score: number;
  avg_latency_ms: number;
  total_defects: number;
  last_inspection_at: string | null;
}

export interface TimeBucket {
  bucket: string;
  passed: number;
  failed: number;
  review: number;
  out_of_scope: number;
  avg_score: number;
}

export interface TimeSeries {
  buckets: TimeBucket[];
  interval: string;
}

export interface HistogramBin {
  lower: number;
  upper: number;
  passed: number;
  failed: number;
}

export interface Distribution {
  bins: HistogramBin[];
  threshold: number;
}

export interface AurocResult {
  auroc: number;
  n: number;
  n_positive: number;
  n_negative: number;
  se: number;
  ci_low: number;
  ci_high: number;
}

/** Metrics for the four-state policy the station actually deploys. */
export interface PolicyMetrics {
  n: number;
  decided: number;
  review: number;
  out_of_scope: number;
  coverage: number;
  review_rate: number;
  out_of_scope_rate: number;
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  accuracy_on_decided: number;
  precision: number;
  recall: number;
  f1: number;
  adjusted_precision: number;
  adjusted_recall: number;
  adjusted_f1: number;
  binary_precision: number;
  binary_recall: number;
  binary_f1: number;
  binary_accuracy: number;
  auroc: AurocResult;
  methodology: string;
}

export interface OrientationBounds {
  enabled: boolean;
  angle_center: number;
  tolerance_deg: number;
  area_frac_mean: number;
  elongation_mean: number;
  n_reference: number;
  source: string;
}

export interface ModelInfo {
  id: number;
  name: string;
  backbone: string;
  layers: string;
  category: string;
  image_size: number;
  coreset_ratio: number;
  trained_at: string;
  train_image_count: number;
  val_image_count: number;
  test_image_count: number;
  image_threshold: number;
  pixel_threshold: number;
  score_min: number;
  score_max: number;
  review_low: number;
  review_high: number;
  ood_score_threshold: number;
  ood_area_threshold: number;
  metrics: Record<string, unknown>;
  orientation?: OrientationBounds;
  is_active: boolean;
}

export interface TrainStatus {
  state: "idle" | "running" | "done" | "error";
  stage: string | null;
  progress: number;
  message: string | null;
  started_at: string | null;
  finished_at: string | null;
  model_id: number | null;
  profile_id: number | null;
  log: string[];
}

export interface EngineStatus {
  mode: EngineMode;
  ready: boolean;
  error: string | null;
  real_ai?: boolean | null;
  description?: string | null;
  model_path?: string | null;
}
