<script setup lang="ts">
import { computed, ref } from 'vue'
import BatchReport from './BatchReport.vue'
import {
  classInfo,
  formatDimensions,
  normalizePercent,
  riskInfo,
  severityInfo,
  statusInfo,
} from '../constants'
import type { ClassInfo, LabelMeta } from '../constants'
import {
  downloadImage,
  downloadJson,
} from '../api'
import type {
  BatchResult,
  CalibrationStep,
  ClassificationResult,
  GatewayStep,
  PipelineResult,
  PreprocessStep,
  SeverityStep,
} from '../types/api'

interface Props {
  result: PipelineResult | null
  batchResult: BatchResult | null
  processing: boolean
  error: string
}

interface EvidenceViewModel {
  result: PipelineResult
  gateway: GatewayStep
  preprocess: PreprocessStep
  resnet: ClassificationResult
  clip: ClassificationResult
  severityStep: SeverityStep
  calibration: CalibrationStep
  defect: ClassInfo
  rawConfidence: number
  calibratedConfidence: number
  severity: LabelMeta
  risk: LabelMeta
  status: LabelMeta
  recommendation: string
  flags: string[]
  originalSize: string
  processedSize: string
  preprocessOk: boolean
}

const props = defineProps<Props>()
const downloadError = ref('')

const model = computed<EvidenceViewModel | null>(() => {
  if (!props.result) return null
  const steps = props.result.steps ?? {}
  const gateway = steps.gateway ?? {}
  const preprocess = steps.skill1_preprocess ?? {}
  const classify = steps.skill2_classify ?? {}
  const resnet = classify.resnet ?? {}
  const clip = classify.clip ?? {}
  const severityStep = steps.skill3_severity ?? {}
  const calibration = steps.skill4_calibration ?? {}
  const defect = classInfo(props.result.defect_class || resnet.predicted_class)
  const rawConfidence = Number(calibration.original_confidence ?? resnet.confidence ?? 0)
  const calibratedConfidence = normalizePercent(
    props.result.calibrated_confidence
      ?? calibration.calibrated_confidence
      ?? rawConfidence
  )
  const severity = severityInfo(props.result.severity || severityStep.severity)
  const risk = riskInfo(props.result.risk_level || severityStep.risk_level)
  const status = statusInfo(props.result.overall_status)
  const recommendation = severityStep.recommendation || (props.result.overall_status === 'needs_review'
    ? '当前结果置信度不足，建议由检测人员复核原始图像。'
    : '结合原始试样与工艺要求进行最终复核。')

  return {
    result: props.result,
    gateway,
    preprocess,
    resnet,
    clip,
    severityStep,
    calibration,
    defect,
    rawConfidence,
    calibratedConfidence,
    severity,
    risk,
    status,
    recommendation,
    flags: props.result.uncertainty_flags || [],
    originalSize: formatDimensions(preprocess.original_size),
    processedSize: formatDimensions(preprocess.processed_size),
    preprocessOk: ['success', 'partial'].includes(preprocess.status || ''),
  }
})

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : '未知错误'
}

async function downloadReport(): Promise<void> {
  const current = props.result
  if (!current) return
  downloadError.value = ''
  try {
    const base = current.filename || 'report'
    await downloadJson(current, `${base}_report.json`)
  } catch (error: unknown) {
    downloadError.value = `下载失败：${errorMessage(error)}`
  }
}

async function downloadSingleImage(suffix: 'original' | 'processed'): Promise<void> {
  const current = props.result
  if (!current) return
  downloadError.value = ''
  try {
    const base = current.filename || 'image'
    const value = suffix === 'original'
      ? current.original_image_base64
      : current.processed_image_base64
    if (!value) throw new Error('该图像不存在')
    await downloadImage(value, `${base}_${suffix}.png`)
  } catch (error: unknown) {
    downloadError.value = `下载失败：${errorMessage(error)}`
  }
}
</script>

<template>
  <section class="tab-panel">
    <div v-if="batchResult">
      <BatchReport :batch="batchResult" />
    </div>

    <template v-else-if="model">
      <div class="report-grid">
        <section class="report-section wide">
          <h3>判定摘要 <small>{{ model.result.filename || '未命名试样' }}</small></h3>
          <div class="report-row">
            <span class="report-label">最终分类</span>
            <span class="report-value"><strong>{{ model.defect.zh }}</strong> · {{ model.defect.en }} · {{ model.defect.note }}</span>
          </div>
          <div class="report-row">
            <span class="report-label">综合结论</span>
            <span class="report-value">
              <span class="badge" :class="model.status.tone">{{ model.status.label }}</span>
              置信度 {{ model.calibratedConfidence.toFixed(1) }}% · {{ model.severity.label }} · {{ model.risk.label }}
            </span>
          </div>
          <div class="report-row">
            <span class="report-label">处置建议</span>
            <span class="report-value">{{ model.recommendation }}</span>
          </div>
        </section>

        <section class="report-section">
          <h3>识别与校准 <small>Skill 2 / Skill 4</small></h3>
          <div class="report-row">
            <span class="report-label">最终分类</span>
            <span class="report-value">{{ model.result.defect_class || model.resnet.predicted_class || '—' }}</span>
          </div>
          <div v-if="model.resnet.predicted_class" class="report-row">
            <span class="report-label">ResNet-50</span>
            <span class="report-value">{{ model.resnet.predicted_class }} · {{ normalizePercent(model.resnet.confidence).toFixed(1) }}%</span>
          </div>
          <div v-if="model.clip.predicted_class" class="report-row">
            <span class="report-label">CLIP 零样本</span>
            <span class="report-value">{{ model.clip.predicted_class }} · {{ normalizePercent(model.clip.confidence).toFixed(1) }}%</span>
          </div>
          <div class="report-row">
            <span class="report-label">原始置信度</span>
            <span class="report-value">{{ (model.rawConfidence * 100).toFixed(1) }}%</span>
          </div>
          <div class="report-row">
            <span class="report-label">校准后置信度</span>
            <span class="report-value"><strong>{{ model.calibratedConfidence.toFixed(1) }}%</strong></span>
          </div>
          <div class="report-row">
            <span class="report-label">不确定性</span>
            <span class="report-value">
              <span class="badge" :class="model.calibration.uncertain ? 'yellow' : 'green'">
                {{ model.calibration.uncertain ? '需要关注' : '稳定' }}
              </span>
            </span>
          </div>
        </section>

        <section class="report-section">
          <h3>严重程度评估 <small>Skill 3</small></h3>
          <div class="report-row">
            <span class="report-label">严重程度</span>
            <span class="report-value"><span class="badge" :class="model.severity.tone">{{ model.severity.label }}</span></span>
          </div>
          <div class="report-row">
            <span class="report-label">风险等级</span>
            <span class="report-value"><span class="badge" :class="model.risk.tone">{{ model.risk.label }}</span></span>
          </div>
          <div class="report-row">
            <span class="report-label">缺陷占比</span>
            <span class="report-value">{{ ((Number(model.severityStep.area_ratio) || 0) * 100).toFixed(1) }}%</span>
          </div>
          <div class="report-row">
            <span class="report-label">处置建议</span>
            <span class="report-value">{{ model.recommendation }}</span>
          </div>
        </section>

        <section class="report-section">
          <h3>输入与预处理 <small>Gateway / Skill 1</small></h3>
          <div class="report-row">
            <span class="report-label">文件</span>
            <span class="report-value">{{ model.result.filename || model.gateway.filename || '—' }}</span>
          </div>
          <div class="report-row">
            <span class="report-label">原始尺寸</span>
            <span class="report-value">{{ model.originalSize || `${model.gateway.width || 0} × ${model.gateway.height || 0} px` }}</span>
          </div>
          <div class="report-row">
            <span class="report-label">预处理尺寸</span>
            <span class="report-value">{{ model.processedSize || '—' }}</span>
          </div>
          <div class="report-row">
            <span class="report-label">文件信息</span>
            <span class="report-value">
              {{ Number(model.gateway.file_size_kb || 0).toFixed(1) }} KB ·
              {{ model.gateway.source || 'unknown' }} · DPI {{ model.preprocess.dpi ?? '—' }}
            </span>
          </div>
          <div class="report-row">
            <span class="report-label">预处理</span>
            <span class="report-value">
              <span class="badge" :class="model.preprocessOk ? 'green' : 'red'">
                {{ model.preprocessOk ? '完成' : (model.preprocess.status || '异常') }}
              </span>
              {{ model.preprocess.processing_time_ms ?? '—' }} ms
            </span>
          </div>
        </section>

        <section class="report-section">
          <h3>流程审计 <small>Gate 1 / Gate 2 / Skill 5</small></h3>
          <div class="report-row">
            <span class="report-label">最终状态</span>
            <span class="report-value">
              <span class="badge" :class="model.status.tone">{{ model.status.label }}</span>
              <code>{{ model.result.overall_status || '—' }}</code>
            </span>
          </div>
          <div class="report-row">
            <span class="report-label">质量门</span>
            <span class="report-value">
              Gate 1 <span class="badge" :class="model.result.gate1_passed ? 'green' : 'yellow'">{{ model.result.gate1_passed ? '通过' : '未通过' }}</span>
              · Gate 2 <span class="badge" :class="model.result.gate2_passed ? 'green' : 'yellow'">{{ model.result.gate2_passed ? '通过' : '未通过' }}</span>
            </span>
          </div>
          <div class="report-row">
            <span class="report-label">不确定标记</span>
            <span class="report-value">
              <template v-if="model.flags.length">
                <span v-for="flag in model.flags" :key="flag" class="badge yellow">{{ flag }}</span>
              </template>
              <span v-else class="badge green">无</span>
            </span>
          </div>
          <div class="report-row">
            <span class="report-label">总耗时</span>
            <span class="report-value">{{ model.result.pipeline_time_ms ?? '—' }} ms</span>
          </div>
        </section>
      </div>

      <div class="dl-bar">
        <span v-if="downloadError" class="download-error">{{ downloadError }}</span>
        <button type="button" @click="downloadReport">下载 JSON 报告</button>
        <button v-if="model.result.original_image_base64" type="button" @click="downloadSingleImage('original')">下载原始图像</button>
        <button v-if="model.result.processed_image_base64" type="button" @click="downloadSingleImage('processed')">下载处理后图像</button>
      </div>
    </template>

    <div v-else class="evidence-empty">
      <div>
        <strong>{{ error ? '本次检测未完成' : processing ? '正在生成检测证据' : '尚无可查看的检测证据' }}</strong>
        <span>{{ error || (processing ? '流程完成后，输入信息、预处理、分类、校准与审计会集中显示在这里。' : '完成一次图像检测后，输入信息、预处理、分类、校准与流程审计会集中显示在这里。') }}</span>
      </div>
    </div>
  </section>
</template>
