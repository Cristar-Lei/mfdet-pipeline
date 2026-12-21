<script setup lang="ts">
import { computed } from 'vue'
import type { CSSProperties } from 'vue'
import {
  classInfo,
  normalizePercent,
  riskInfo,
  severityInfo,
  statusInfo,
} from '../constants'
import type { ClassInfo, LabelMeta } from '../constants'
import type { BatchResult, PipelineResult } from '../types/api'
import type { Tone } from '../types/ui'

interface Props {
  result: PipelineResult | null
  batchResult: BatchResult | null
  processing: boolean
  error: string
}

interface VerdictViewModel {
  mode: 'idle' | 'processing' | 'error' | 'batch' | 'single'
  state: { label: string; tone: Tone }
  code: string
  title: string
  text: string
  defect: ClassInfo
  confidence: number
  severity: LabelMeta
  risk: LabelMeta
  status: LabelMeta
  uncertainty: string
  recommendation: string
  serial: string
}

const EMPTY_CLASS: ClassInfo = { zh: '—', en: 'pending', note: '' }
const emptyLabel: LabelMeta = { label: '—', tone: 'blue' }

const props = defineProps<Props>()

function serialFrom(text: string, prefix: string): string {
  let hash = 0
  for (const char of String(text || 'mfdet')) {
    hash = ((hash << 5) - hash + char.charCodeAt(0)) >>> 0
  }
  return prefix + String(hash % 1000000).padStart(6, '0')
}

const model = computed<VerdictViewModel>(() => {
  if (props.error) {
    return {
      mode: 'error',
      state: { label: '异常', tone: 'red' },
      code: '运行中断',
      title: '检测未完成',
      text: props.error,
      defect: EMPTY_CLASS,
      confidence: 0,
      severity: emptyLabel,
      risk: emptyLabel,
      status: emptyLabel,
      uncertainty: '—',
      recommendation: '',
      serial: 'MFD-ERROR',
    }
  }

  if (props.batchResult) {
    const items = props.batchResult.results || []
    const reviewCount = items.filter(item => item.overall_status === 'needs_review').length
    const needsAttention = Boolean(props.batchResult.failed || reviewCount)
    return {
      mode: 'batch',
      state: { label: '批次完成', tone: needsAttention ? 'yellow' : 'green' },
      code: `${props.batchResult.success} / ${props.batchResult.total}`,
      title: needsAttention ? '批次完成，部分结果需关注' : '批次已全部完成',
      text: `成功 ${props.batchResult.success} 张，失败 ${props.batchResult.failed} 张，建议复核 ${reviewCount} 张。展开下方记录可检查图像与 JSON。`,
      defect: EMPTY_CLASS,
      confidence: 0,
      severity: emptyLabel,
      risk: emptyLabel,
      status: emptyLabel,
      uncertainty: '—',
      recommendation: '',
      serial: serialFrom(`batch-${props.batchResult.batch_id}`, 'BAT-'),
    }
  }

  if (props.result) {
    const steps = props.result.steps || {}
    const resnet = steps.skill2_classify?.resnet ?? {}
    const s3 = steps.skill3_severity ?? {}
    const s4 = steps.skill4_calibration ?? {}
    const defect = classInfo(props.result.defect_class || resnet.predicted_class)
    const confidence = normalizePercent(
      props.result.calibrated_confidence
        ?? s4.calibrated_confidence
        ?? resnet.confidence
        ?? props.result.classification_confidence,
    )
    const severity = severityInfo(props.result.severity || s3.severity)
    const risk = riskInfo(props.result.risk_level || s3.risk_level)
    const status = statusInfo(props.result.overall_status)
    const flags = props.result.uncertainty_flags || []
    const recommendation = s3.recommendation || (props.result.overall_status === 'needs_review'
      ? '当前结果置信度不足，建议由检测人员复核原始图像。'
      : '结合原始试样与工艺要求进行最终复核。')

    return {
      mode: 'single',
      state: status,
      code: '',
      title: '',
      text: '',
      defect,
      confidence,
      severity,
      risk,
      status,
      uncertainty: flags.length ? `${flags.length} 项` : '无',
      recommendation,
      serial: serialFrom(props.result.filename || 'single', 'MFD-'),
    }
  }

  if (props.processing) {
    return {
      mode: 'processing',
      state: { label: '分析中', tone: 'yellow' },
      code: '计算中',
      title: '正在分析试样',
      text: '模型正在完成缺陷分类、严重程度评估和置信度校准。',
      defect: EMPTY_CLASS,
      confidence: 0,
      severity: emptyLabel,
      risk: emptyLabel,
      status: emptyLabel,
      uncertainty: '—',
      recommendation: '',
      serial: 'MFD-WAIT',
    }
  }

  return {
    mode: 'idle',
    state: { label: '待检', tone: '' },
    code: '尚未检测',
    title: '等待试样分析',
    text: '检测完成后，这里会显示缺陷类别、校准置信度、风险等级与处置建议。',
    defect: EMPTY_CLASS,
    confidence: 0,
    severity: emptyLabel,
    risk: emptyLabel,
    status: emptyLabel,
    uncertainty: '—',
    recommendation: '',
    serial: 'MFD-000000',
  }
})

const confidenceStyle = computed<CSSProperties>(() => ({
  left: `calc(${model.value.confidence || 0}% - 1px)`,
}))
</script>

<template>
  <aside class="verdict-panel" aria-labelledby="verdict-title">
    <div class="verdict-head">
      <div>
        <span class="section-kicker">最终判定</span>
        <h2 id="verdict-title">检测结论</h2>
      </div>
      <span class="verdict-state" :class="model.state?.tone">{{ model.state?.label }}</span>
    </div>

    <div v-if="model.mode === 'single'" class="verdict-result">
      <div class="verdict-class">
        <span class="verdict-class-zh">{{ model.defect.zh }}</span>
        <code class="verdict-class-en">{{ model.defect.en }}</code>
      </div>
      <div class="confidence-block">
        <div class="confidence-head">
          <span>校准置信度</span>
          <strong>{{ model.confidence.toFixed(1) }}%</strong>
        </div>
        <div class="confidence-track" aria-hidden="true">
          <span class="confidence-marker" :style="confidenceStyle" />
        </div>
        <div class="confidence-ticks" aria-hidden="true">
          <span>0</span><span>50</span><span>80</span><span>100</span>
        </div>
      </div>
      <dl class="verdict-metrics">
        <div class="verdict-metric"><dt>严重程度</dt><dd>{{ model.severity.label }}</dd></div>
        <div class="verdict-metric"><dt>风险等级</dt><dd>{{ model.risk.label }}</dd></div>
        <div class="verdict-metric"><dt>流程状态</dt><dd>{{ model.status.label }}</dd></div>
        <div class="verdict-metric"><dt>不确定标记</dt><dd>{{ model.uncertainty }}</dd></div>
      </dl>
      <div class="recommendation">
        <span>处置建议</span>
        <p>{{ model.recommendation }}</p>
      </div>
    </div>

    <div v-else-if="model.mode === 'batch' || model.mode === 'processing' || model.mode === 'error'" class="verdict-empty">
      <div class="verdict-empty-code">{{ model.code }}</div>
      <h3>{{ model.title }}</h3>
      <p>{{ model.text }}</p>
      <ul v-if="model.mode === 'processing'">
        <li>ResNet-50 六类分类</li>
        <li>严重程度与风险校准</li>
        <li>本地计算，不上传第三方</li>
      </ul>
    </div>

    <div v-else class="verdict-empty">
      <div class="verdict-empty-code">尚未检测</div>
      <h3>等待试样分析</h3>
      <p>检测完成后，这里会显示缺陷类别、校准置信度、风险等级与处置建议。</p>
      <ul>
        <li>ResNet-50 六类分类</li>
        <li>严重程度与风险校准</li>
        <li>本地计算，不上传第三方</li>
      </ul>
    </div>

    <div class="verdict-foot">
      <span>检测编号</span>
      <strong>{{ model.serial }}</strong>
    </div>
  </aside>
</template>
