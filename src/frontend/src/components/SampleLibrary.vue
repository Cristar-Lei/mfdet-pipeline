<script setup lang="ts">
import { ref, watch } from 'vue'
import {
  classInfo,
  riskInfo,
  severityInfo,
  statusInfo,
  toDataUrl,
} from '../constants'
import {
  downloadGalleryZip,
  downloadImage,
  downloadJson,
  getGallery,
} from '../api'
import type { GalleryImageSample, PipelineResult } from '../types/api'

interface Props {
  active: boolean
}

const props = defineProps<Props>()

const loaded = ref(false)
const loading = ref(false)
const error = ref('')
const downloadError = ref('')
const jsonSamples = ref<PipelineResult[]>([])
const imageSamples = ref<GalleryImageSample[]>([])

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : '未知错误'
}

async function loadGallery(): Promise<void> {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const data = await getGallery()
    jsonSamples.value = data.json_samples || []
    imageSamples.value = data.image_samples || []
    loaded.value = true
  } catch (requestError: unknown) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
}

watch(
  () => props.active,
  (active: boolean) => {
    if (active && !loaded.value && !loading.value) loadGallery()
  },
  { immediate: true },
)

function summary(item: PipelineResult): Record<string, string | null> {
  const defect = classInfo(item.defect_class)
  return {
    filename: item.filename,
    defect_class: `${defect.zh} (${item.defect_class || 'unknown'})`,
    severity: severityInfo(item.severity).label,
    risk_level: riskInfo(item.risk_level).label,
    calibrated_confidence: item.calibrated_confidence != null
      ? `${(Number(item.calibrated_confidence) * 100).toFixed(1)}%`
      : null,
    overall_status: statusInfo(item.overall_status).label,
  }
}

async function downloadSampleJson(index: number): Promise<void> {
  downloadError.value = ''
  try {
    const item = jsonSamples.value[index]
    await downloadJson(item, `${item.filename || 'report'}_report.json`)
  } catch (requestError: unknown) {
    downloadError.value = `下载失败：${errorMessage(requestError)}`
  }
}

async function downloadSampleImage(
  index: number,
  suffix: 'original' | 'processed',
): Promise<void> {
  downloadError.value = ''
  try {
    const item = imageSamples.value[index]
    const value = suffix === 'original'
      ? item.original_image_base64
      : item.processed_image_base64
    if (!value) throw new Error('该图像不存在')
    const name = `${item.filename || 'image'}_${suffix}.png`
    await downloadImage(value, name)
  } catch (requestError: unknown) {
    downloadError.value = `下载失败：${errorMessage(requestError)}`
  }
}

async function downloadAll(): Promise<void> {
  downloadError.value = ''
  try {
    await downloadGalleryZip()
  } catch (requestError: unknown) {
    downloadError.value = `下载失败：${errorMessage(requestError)}`
  }
}
</script>

<template>
  <section class="tab-panel">
    <div v-if="!loaded" class="sample-intro">
      <div>
        <strong>{{ loading ? '正在载入样本' : error ? '样本加载失败' : '代表性样本库' }}</strong>
        <span>{{ loading ? '正在计算少量 JSON 结果与图像对比...' : error || '载入少量检测结果和原图/预处理对比，快速了解系统输出。' }}</span>
      </div>
      <button v-if="!loading" class="primary-outline" type="button" @click="loadGallery">
        {{ error ? '重试' : '载入样本' }}
      </button>
    </div>

    <template v-else>
      <div class="dl-bar">
        <span v-if="downloadError" class="download-error">{{ downloadError }}</span>
        <button type="button" @click="loadGallery">刷新样本</button>
        <button type="button" @click="downloadAll">打包下载</button>
      </div>

      <div class="gallery-section">
        <div class="gallery-header">
          <h3>结构化检测结果</h3>
          <div class="gallery-actions">
            <button type="button" @click="loadGallery">刷新</button>
            <button type="button" @click="downloadAll">打包下载</button>
          </div>
        </div>
        <div v-if="jsonSamples.length" class="json-gallery">
          <div v-for="(item, index) in jsonSamples" :key="`${item.filename}-${index}`" class="json-card">
            <button class="card-dl" type="button" @click="downloadSampleJson(index)">下载</button>
            <div class="card-title">{{ item.filename || `样本 ${index + 1}` }}</div>
            <pre>{{ JSON.stringify(summary(item), null, 2) }}</pre>
          </div>
        </div>
        <div v-else class="gallery-loading">暂无 JSON 样本</div>
      </div>

      <div class="gallery-section">
        <div class="gallery-header">
          <h3>原图与预处理对比</h3>
          <div class="gallery-actions">
            <button type="button" @click="loadGallery">刷新</button>
            <button type="button" @click="downloadAll">打包下载</button>
          </div>
        </div>
        <div v-if="imageSamples.length" class="img-compare-gallery">
          <template v-for="(item, index) in imageSamples" :key="`${item.filename}-${index}`">
            <div class="img-compare-cell">
              <button class="cell-dl" type="button" @click="downloadSampleImage(index, 'original')">下载</button>
              <img :src="toDataUrl(item.original_image_base64)" :alt="`${item.filename} 原始图像`" />
              <div class="cell-label">原始 · {{ item.filename }}</div>
            </div>
            <div class="img-compare-cell">
              <button class="cell-dl" type="button" @click="downloadSampleImage(index, 'processed')">下载</button>
              <img :src="toDataUrl(item.processed_image_base64)" :alt="`${item.filename} 预处理后图像`" />
              <div class="cell-label">预处理后 · {{ item.filename }}</div>
            </div>
          </template>
        </div>
        <div v-else class="gallery-loading">暂无图像样本</div>
      </div>
    </template>
  </section>
</template>
