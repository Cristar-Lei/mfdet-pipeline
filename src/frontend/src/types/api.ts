export type KnownDefectClass =
  | 'crazing'
  | 'inclusion'
  | 'patches'
  | 'pitted_surface'
  | 'scratches'
  | 'rolled-in_scale'

export type OverallStatus =
  | 'pending'
  | 'completed_high_confidence'
  | 'completed_medium_confidence'
  | 'needs_review'
  | 'gateway_failed'
  | 'error'

export type Severity = 'minor' | 'moderate' | 'severe' | 'unknown' | ''
export type RiskLevel = 'low' | 'medium' | 'high' | 'unknown' | ''

export interface GatewayStep {
  valid?: boolean
  error?: string | null
  filename?: string
  source?: string
  width?: number
  height?: number
  channels?: number
  format?: string
  file_size_kb?: number
  metadata?: Record<string, unknown>
}

export interface PreprocessStep {
  status?: 'success' | 'partial' | 'failed' | ''
  original_size?: number[]
  processed_size?: number[]
  dpi?: number | number[] | null
  processing_time_ms?: number
  errors?: string[]
  error?: string
}

export interface GateStep {
  passed?: boolean
  method?: string
  confidence?: number
  threshold?: number
}

export interface ClassificationResult {
  method?: string
  predicted_class?: KnownDefectClass | 'unknown'
  predicted_class_idx?: number
  confidence?: number
  all_probs?: Record<string, number>
  bboxes?: number[][]
  error?: string
}

export interface ClassificationStep {
  resnet?: ClassificationResult
  clip?: ClassificationResult
  error?: string
}

export interface SeverityStep {
  severity?: Severity
  risk_level?: RiskLevel
  area_ratio?: number
  bbox_count?: number
  recommendation?: string
  error?: string
}

export interface CalibrationStep {
  applied?: boolean
  original_confidence?: number
  calibrated_confidence?: number
  uncertain?: boolean
  very_uncertain?: boolean
  notes?: string
  error?: string
}

export interface PipelineSteps {
  gateway?: GatewayStep
  skill1_preprocess?: PreprocessStep
  gate1?: GateStep
  skill2_classify?: ClassificationStep
  gate2?: GateStep
  skill3_severity?: SeverityStep
  skill4_calibration?: CalibrationStep
  skill5_aggregation_error?: string
}

export interface PipelineResult {
  filename: string
  source?: string
  overall_status: OverallStatus
  error?: string
  pipeline_time_ms?: number
  steps?: PipelineSteps
  image_width?: number
  image_height?: number
  file_size_kb?: number
  preprocess_status?: string
  processed_size?: number[]
  preprocess_time_ms?: number
  defect_class?: string
  defect_class_idx?: number
  classification_confidence?: number
  classification_method?: string
  clip_class?: string
  clip_confidence?: number
  resnet_class?: string
  resnet_confidence?: number
  severity?: Severity
  risk_level?: RiskLevel
  area_ratio?: number
  bbox_count?: number
  recommendation?: string
  calibration_applied?: boolean
  calibrated_confidence?: number
  calibration_notes?: string
  gate1_passed?: boolean
  gate2_passed?: boolean
  uncertainty_flags?: string[]
  original_image_base64?: string
  processed_image_base64?: string
}

export interface BatchResultItem {
  filename: string
  defect_class: string
  calibrated_confidence: number
  severity: string
  risk_level: string
  overall_status: OverallStatus | string
  pipeline_time_ms: number
  processed_size?: number[]
  original_size?: number[]
  error?: string
  original_image_base64?: string
  processed_image_base64?: string
}

export interface BatchItemDetails extends BatchResultItem {
  original_image_base64: string
  processed_image_base64: string
}

export interface BatchResult {
  batch_id: number
  total: number
  success: number
  failed: number
  results: BatchResultItem[]
}

export interface BatchTaskStarted {
  task_id: string
  status: 'pending' | 'processing'
  total: number
}

export interface BatchTaskStatus {
  task_id: string
  status: 'pending' | 'processing' | 'completed' | 'failed'
  total: number
  completed: number
  success: number
  failed: number
  results: BatchResultItem[]
  batch_id: number | null
  error: string | null
}

export interface GalleryImageSample {
  filename: string
  defect_class: string
  severity: string
  original_image_base64: string
  processed_image_base64: string
}

export interface GalleryResponse {
  json_samples: PipelineResult[]
  image_samples: GalleryImageSample[]
}

export interface ApiErrorResponse {
  error?: string
  message?: string
}
