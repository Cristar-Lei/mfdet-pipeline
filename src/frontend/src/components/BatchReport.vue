<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  classInfo,
  riskInfo,
  severityInfo,
  statusInfo,
  toDataUrl,
} from '../constants'
import {
  downloadBatchZip,
  downloadImage,
  downloadJson,
  getBatchItem,
} from '../api'
import type {
  BatchItemDetails,
  BatchResult,
  BatchResultItem,
} from '../types/api'

const props = defineProps<{ batch: BatchResult }>()

const expanded = ref<number>(-1)
const loadingIndex = ref<number>(-1)
const loaded = ref<Record<number, BatchItemDetails>>({})
const loadErrors = ref<Record<number, string>>({})
const downloadError = ref('')

const results = computed<BatchResultItem[]>(() => props.batch.results || [])
const totalTime = computed<number>(() => results.value.reduce(
  (sum, item) => sum + Number(item.pipeline_time_ms || 0),
  0,
))
const reviewCount = computed<number>(() => results.value.filter(
  item => item.overall_status === 'needs_review',
).length)

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : '未知错误'
}

async function toggleRow(index: number): Promise<void> {
  if (expanded.value === index) {
    expanded.value = -1
    return
  }
  expanded.value = index
  if (loaded.value[index] || !props.batch.batch_id) return

  loadingIndex.value = index
  loadErrors.value = { ...loadErrors.value, [index]: '' }
  try {
    const data = await getBatchItem(props.batch.batch_id, index)
    loaded.value = { ...loaded.value, [index]: data }
  } catch (error: unknown) {
    loadErrors.value = { ...loadErrors.value, [index]: errorMessage(error) }
  } finally {
    loadingIndex.value = -1
  }
}

function imageSrc(
  item: BatchItemDetails | undefined,
  field: 'original_image_base64' | 'processed_image_base64',
): string {
  return toDataUrl(item?.[field])
}

function filename(item: { filename?: string } | undefined, index: number): string {
  return item?.filename || `样本_${index + 1}`
}

async function downloadItemJson(index: number): Promise<void> {
  downloadError.value = ''
  try {
    const item = results.value[index]
    await downloadJson(item, `${filename(item, index)}_report.json`)
  } catch (error: unknown) {
    downloadError.value = `下载失败：${errorMessage(error)}`
  }
}

async function downloadItemImage(index: number, suffix: 'original' | 'processed'): Promise<void> {
  downloadError.value = ''
  try {
    const full = loaded.value[index]
    const value = suffix === 'original'
      ? full?.original_image_base64
      : full?.processed_image_base64
    if (!value) throw new Error('该图像尚未加载')
    const name = `${filename(full, index)}_${suffix}.png`
    await downloadImage(value, name)
  } catch (error: unknown) {
    downloadError.value = `下载失败：${errorMessage(error)}`
  }
}

async function downloadAllJson(): Promise<void> {
  downloadError.value = ''
  try {
    await downloadJson(props.batch, 'batch_report.json')
  } catch (error: unknown) {
    downloadError.value = `下载失败：${errorMessage(error)}`
  }
}

async function downloadAllZip(): Promise<void> {
  downloadError.value = ''
  try {
    await downloadBatchZip(props.batch.batch_id)
  } catch (error: unknown) {
    downloadError.value = `下载失败：${errorMessage(error)}`
  }
}
</script>

<template>
  <div class="report-grid">
    <section class="report-section wide">
      <h3>批量处理概览 <small>{{ results.length }} 条记录</small></h3>
      <div class="batch-summary">
        <span>接收文件<strong>{{ batch.total }}</strong></span>
        <span>成功处理<strong>{{ batch.success }}</strong></span>
        <span>失败 / 复核<strong>{{ batch.failed }} / {{ reviewCount }}</strong></span>
      </div>

      <div v-if="results.length" class="batch-table-wrap">
        <table class="batch-table">
          <thead>
            <tr>
              <th>#</th>
              <th>文件名</th>
              <th>分类</th>
              <th>置信度</th>
              <th>严重程度</th>
              <th>风险等级</th>
              <th>状态</th>
              <th>耗时</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="(item, index) in results" :key="index">
              <tr
                class="batch-row"
                tabindex="0"
                :aria-expanded="expanded === index"
                title="展开检测详情"
                @click="toggleRow(index)"
                @keydown.enter.prevent="toggleRow(index)"
                @keydown.space.prevent="toggleRow(index)"
              >
                <td>{{ index + 1 }}</td>
                <td>{{ filename(item, index) }}</td>
                <td>
                  {{ classInfo(item.defect_class).zh }}
                  <span class="cell-sub">{{ item.defect_class || '—' }}</span>
                </td>
                <td>{{ item.calibrated_confidence ? `${(item.calibrated_confidence * 100).toFixed(1)}%` : '—' }}</td>
                <td><span class="badge" :class="severityInfo(item.severity).tone">{{ severityInfo(item.severity).label }}</span></td>
                <td><span class="badge" :class="riskInfo(item.risk_level).tone">{{ riskInfo(item.risk_level).label }}</span></td>
                <td><span class="badge" :class="statusInfo(item.overall_status).tone">{{ statusInfo(item.overall_status).label }}</span></td>
                <td>{{ item.pipeline_time_ms ?? '—' }} ms</td>
              </tr>

              <tr v-if="expanded === index" class="row-detail">
                <td colspan="8">
                  <div v-if="loadingIndex === index" class="gallery-loading">
                    <span class="spinner" />正在载入图像与完整结果...
                  </div>
                  <div v-else-if="loadErrors[index]" class="gallery-loading">
                    {{ loadErrors[index] }}
                    <button class="primary-outline" type="button" @click="toggleRow(index)">关闭</button>
                  </div>
                  <template v-else-if="loaded[index]">
                    <div class="detail-grid">
                      <div class="detail-image">
                        原始图像 · {{ (item.original_size || []).join(' × ') || '尺寸未知' }}
                        <img :src="imageSrc(loaded[index], 'original_image_base64')" :alt="`${filename(item, index)} 原始图像`" />
                      </div>
                      <div class="detail-image">
                        预处理后 · {{ (item.processed_size || []).join(' × ') || '尺寸未知' }}
                        <img :src="imageSrc(loaded[index], 'processed_image_base64')" :alt="`${filename(item, index)} 预处理后图像`" />
                      </div>
                    </div>
                    <div class="detail-actions">
                      <button type="button" @click="downloadItemImage(index, 'original')">下载原始图像</button>
                      <button type="button" @click="downloadItemImage(index, 'processed')">下载处理后图像</button>
                      <button type="button" @click="downloadItemJson(index)">下载该条 JSON</button>
                    </div>
                    <pre class="json-view">{{ JSON.stringify(item, null, 2) }}</pre>
                  </template>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>

      <div v-else class="gallery-loading">没有可展示的检测结果。</div>
      <div class="report-row">
        <span class="report-label">累计推理耗时</span>
        <span class="report-value">{{ totalTime }} ms</span>
      </div>
    </section>

    <div class="dl-bar wide">
      <span v-if="downloadError" class="download-error">{{ downloadError }}</span>
      <button type="button" @click="downloadAllJson">下载全部 JSON</button>
      <button type="button" @click="downloadAllZip">打包下载 JSON 与图片</button>
    </div>
  </div>
</template>
