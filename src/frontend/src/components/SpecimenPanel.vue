<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { formatDimensions, toDataUrl } from '../constants'
import type { PipelineResult } from '../types/api'
import type { PipelineUiStep, StepStatus } from '../types/ui'

interface Props {
  files: File[]
  previewUrl: string
  result: PipelineResult | null
  processing: boolean
  steps: PipelineUiStep[]
  pipelineHint: string
}

const props = defineProps<Props>()

type ViewMode = 'original' | 'processed'

const viewMode = ref<ViewMode>('original')
const naturalMeta = ref<Record<ViewMode, string>>({ original: '', processed: '' })

const originalSrc = computed<string>(() => {
  if (props.result?.original_image_base64) {
    return toDataUrl(props.result.original_image_base64)
  }
  return props.previewUrl
})

const processedSrc = computed<string>(() => {
  return toDataUrl(props.result?.processed_image_base64)
})

const hasImage = computed<boolean>(() => Boolean(originalSrc.value || processedSrc.value))
const hasComparison = computed<boolean>(() => Boolean(originalSrc.value && processedSrc.value))

const activeSrc = computed<string>(() => {
  if (viewMode.value === 'processed' && processedSrc.value) return processedSrc.value
  return originalSrc.value || processedSrc.value
})

const stageMeta = computed<string>(() => {
  const preprocess = props.result?.steps?.skill1_preprocess || {}
  const originalSize = formatDimensions(preprocess.original_size)
  const processedSize = formatDimensions(preprocess.processed_size)
  if (viewMode.value === 'processed') {
    return processedSize || naturalMeta.value.processed || '读取尺寸...'
  }
  return originalSize || naturalMeta.value.original || '读取尺寸...'
})

const caption = computed<string>(() => (viewMode.value === 'processed' ? '预处理后图像' : '原始试样'))

const emptyState = computed<{ title: string; text: string }>(() => {
  if (props.files.length > 1) {
    return {
      title: `已选择 ${props.files.length} 个文件`,
      text: '批量任务完成后，可在“检测证据”中展开每张图像查看详情。',
    }
  }
  if (props.files.length === 1 && !hasImage.value) {
    return {
      title: '压缩包已进入待检区',
      text: '开始检测后会提取其中图像，并在下方展示批量结果。',
    }
  }
  return {
    title: '等待试样进入检测视野',
    text: '上传单张图像后可在这里检查原图与预处理结果；批量任务会展示完整列表。',
  }
})

watch(
  () => props.result,
  (result: PipelineResult | null) => {
    if (result?.processed_image_base64) {
      viewMode.value = 'processed'
    } else if (result?.original_image_base64) {
      viewMode.value = 'original'
    }
  },
)

watch(
  () => props.previewUrl,
  (value: string) => {
    if (value) {
      naturalMeta.value = { original: '', processed: '' }
      viewMode.value = 'original'
    }
  },
)

function onImageLoad(event: Event): void {
  const img = event.target
  if (!(img instanceof HTMLImageElement)) return
  if (!naturalMeta.value[viewMode.value]) {
    naturalMeta.value = {
      ...naturalMeta.value,
      [viewMode.value]: `${img.naturalWidth} × ${img.naturalHeight} px`,
    }
  }
}

const STEP_LABELS: Record<StepStatus, string> = {
  waiting: '等待',
  active: '处理中',
  done: '完成',
  error: '失败',
}

function stepLabel(status: StepStatus): string {
  return STEP_LABELS[status]
}
</script>

<template>
  <section class="specimen-panel" aria-labelledby="specimen-title">
    <div class="viewer-head">
      <div>
        <span class="section-kicker">检测视野</span>
        <h2 id="specimen-title">试样图像</h2>
      </div>
      <div v-if="hasComparison" class="viewer-tabs" aria-label="切换图像">
        <button
          class="viewer-tab"
          :class="{ active: viewMode === 'original' }"
          type="button"
          @click="viewMode = 'original'"
        >
          原始图像
        </button>
        <button
          class="viewer-tab"
          :class="{ active: viewMode === 'processed' }"
          type="button"
          @click="viewMode = 'processed'"
        >
          预处理后
        </button>
      </div>
    </div>

    <div class="specimen-stage" :class="{ 'is-scanning': processing }">
      <div class="stage-index" aria-hidden="true">MFD / 01</div>

      <div v-if="!hasImage" class="viewer-empty">
        <div class="empty-reticle" aria-hidden="true"><span class="reticle-core" /></div>
        <strong>{{ emptyState.title }}</strong>
        <p>{{ emptyState.text }}</p>
      </div>

      <div v-else class="viewer-canvas">
        <span class="stage-corner tl" />
        <span class="stage-corner tr" />
        <span class="stage-corner bl" />
        <span class="stage-corner br" />
        <img :src="activeSrc" alt="待检试样图像" @load="onImageLoad" />
        <div class="stage-caption">
          <span>{{ caption }}</span>
          <span>{{ stageMeta }}</span>
        </div>
      </div>

      <div class="scan-line" aria-hidden="true" />
    </div>

    <div class="pipeline-block">
      <div class="pipeline-label">
        <span>检测流程</span>
        <span>{{ pipelineHint }}</span>
      </div>
      <div v-if="steps.length" class="pipeline" aria-label="检测流程步骤">
        <div
          v-for="(step, index) in steps"
          :key="step.id"
          class="pipeline-step"
          :class="step.status"
        >
          <span class="step-index">{{ String(index + 1).padStart(2, '0') }}</span>
          <span class="step-name">{{ step.label }}</span>
          <span class="step-status">
            <span v-if="step.status === 'active'" class="spinner" />
            {{ step.status === 'active' ? '处理中' : stepLabel(step.status) }}
          </span>
        </div>
      </div>
    </div>
  </section>
</template>
