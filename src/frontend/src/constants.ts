import type {
  KnownDefectClass,
  OverallStatus,
  RiskLevel,
  Severity,
} from './types/api'
import type { Tone } from './types/ui'

export interface ClassInfo {
  zh: string
  en: string
  note: string
}

export interface LabelMeta {
  label: string
  tone: Tone
}

export const CLASS_META: Record<KnownDefectClass, { zh: string; note: string }> = {
  crazing: { zh: '裂纹', note: '细密表面开裂' },
  inclusion: { zh: '夹杂', note: '非金属夹杂物' },
  patches: { zh: '斑块', note: '表面局部斑块' },
  pitted_surface: { zh: '麻面', note: '点蚀与麻坑' },
  scratches: { zh: '划伤', note: '机械划擦痕迹' },
  'rolled-in_scale': { zh: '氧化皮压入', note: '轧制氧化皮压入' },
}

const SEVERITY_META: Record<Exclude<Severity, 'unknown' | ''>, LabelMeta> = {
  minor: { label: '轻微', tone: 'green' },
  moderate: { label: '中度', tone: 'yellow' },
  severe: { label: '严重', tone: 'red' },
}

const RISK_META: Record<Exclude<RiskLevel, 'unknown' | ''>, LabelMeta> = {
  low: { label: '低风险', tone: 'green' },
  medium: { label: '中风险', tone: 'yellow' },
  high: { label: '高风险', tone: 'red' },
}

const STATUS_META: Record<OverallStatus, LabelMeta> = {
  pending: { label: '处理中', tone: 'yellow' },
  completed_high_confidence: { label: '高置信完成', tone: 'green' },
  completed_medium_confidence: { label: '中置信完成', tone: 'yellow' },
  needs_review: { label: '建议复核', tone: 'red' },
  gateway_failed: { label: '输入无效', tone: 'red' },
  error: { label: '处理失败', tone: 'red' },
}

export function classInfo(name?: string | null): ClassInfo {
  const meta = name && name in CLASS_META
    ? CLASS_META[name as KnownDefectClass]
    : undefined
  return {
    zh: meta?.zh || name || '未识别',
    en: name || 'pending',
    note: meta?.note || '未知类别',
  }
}

export function normalizePercent(value: number | string | null | undefined): number {
  const number = Number(value)
  if (!Number.isFinite(number)) return 0
  return Math.max(0, Math.min(100, number * 100))
}

export function toDataUrl(value?: string | null, mime = 'image/png'): string {
  if (!value) return ''
  if (value.startsWith('data:')) return value
  let detectedMime = mime
  if (value.startsWith('/9j/')) detectedMime = 'image/jpeg'
  else if (value.startsWith('iVBOR')) detectedMime = 'image/png'
  else if (value.startsWith('R0lGOD')) detectedMime = 'image/gif'
  else if (value.startsWith('UklGR')) detectedMime = 'image/webp'
  else if (value.startsWith('Qk')) detectedMime = 'image/bmp'
  return `data:${detectedMime};base64,${value}`
}

export function formatDimensions(size?: readonly number[] | null): string {
  if (!Array.isArray(size) || size.length < 2) return ''
  return `${size[0]} × ${size[1]} px`
}

export function formatFileSize(bytes?: number | null): string {
  const value = Number(bytes || 0)
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / 1024 / 1024).toFixed(1)} MB`
}

export function severityInfo(value?: string | null): LabelMeta {
  if (value && value in SEVERITY_META) {
    return SEVERITY_META[value as keyof typeof SEVERITY_META]
  }
  return { label: value || '未知', tone: 'blue' }
}

export function riskInfo(value?: string | null): LabelMeta {
  if (value && value in RISK_META) {
    return RISK_META[value as keyof typeof RISK_META]
  }
  return { label: value || '未知', tone: 'blue' }
}

export function statusInfo(value?: string | null): LabelMeta {
  if (value && value in STATUS_META) {
    return STATUS_META[value as OverallStatus]
  }
  return { label: value || '未完成', tone: 'yellow' }
}
