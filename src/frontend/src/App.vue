<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import TopBar from './components/TopBar.vue'
import UploadPanel from './components/UploadPanel.vue'
import SpecimenPanel from './components/SpecimenPanel.vue'
import VerdictPanel from './components/VerdictPanel.vue'
import EvidencePanel from './components/EvidencePanel.vue'
import SampleLibrary from './components/SampleLibrary.vue'
import {
  getBatchTask,
  runBatchAsync,
  runSingle,
} from './api'
import type {
  BatchResult,
  BatchTaskStarted,
  BatchTaskStatus,
  PipelineResult,
} from './types/api'
import type {
  DefectMethod,
  PanelName,
  PipelineUiStep,
  RunState,
} from './types/ui'

const selectedFiles = ref<File[]>([])
const method = ref<DefectMethod>('resnet')
const processing = ref(false)
const runMessage = ref('等待输入')
const runState = ref<RunState>('')
const error = ref('')
const previewUrl = ref('')
const result = ref<PipelineResult | null>(null)
const batchResult = ref<BatchResult | null>(null)
const steps = ref<PipelineUiStep[]>([])
const activePanel = ref<PanelName>('evidence')

let progressTimer: number | null = null
let activeStepIndex = 0

const isImageFile = (file: File): boolean => (
  /\.(jpe?g|png|bmp|tiff?)$/i.test(file.name) || file.type.startsWith('image/')
)
const singleImageMode = computed(() => (
  selectedFiles.value.length === 1 && isImageFile(selectedFiles.value[0])
))

const pipelineHint = computed(() => {
  if (!steps.value.length) return '流程尚未运行'
  if (processing.value) return '流程运行中'
  if (error.value) return '流程运行中断'
  if (batchResult.value) return `批量完成，共 ${batchResult.value.total} 张`
  return '全部节点已完成'
})

function createSteps(): PipelineUiStep[] {
  return [
    ['gateway', 'Gateway'],
    ['skill1', '图像预处理'],
    ['gate1', 'Gate 1'],
    ['skill2', '缺陷分类'],
    ['gate2', 'Gate 2'],
    ['skill3', '严重程度'],
    ['skill4', '置信校准'],
    ['skill5', '结果聚合'],
  ].map(([id, label]) => ({ id, label, status: 'waiting' }))
}

function clearPreview(): void {
  if (previewUrl.value) {
    URL.revokeObjectURL(previewUrl.value)
    previewUrl.value = ''
  }
}

function handleFiles(files: File[]): void {
  clearPreview()
  selectedFiles.value = files
  result.value = null
  batchResult.value = null
  error.value = ''
  steps.value = []
  activePanel.value = 'evidence'
  runState.value = ''
  runMessage.value = `已选择 ${files.length} 个文件，等待开始检测`

  if (files.length === 1 && isImageFile(files[0])) {
    previewUrl.value = URL.createObjectURL(files[0])
  }
}

function startProgress(): void {
  steps.value = createSteps()
  activeStepIndex = 0
  steps.value[0].status = 'active'
  progressTimer = window.setInterval(() => {
    if (activeStepIndex >= steps.value.length - 1) return
    steps.value[activeStepIndex].status = 'done'
    activeStepIndex += 1
    steps.value[activeStepIndex].status = 'active'
  }, 420)
}

function finishProgress(success: boolean): void {
  if (progressTimer) {
    window.clearInterval(progressTimer)
    progressTimer = null
  }
  const activeIndex = steps.value.findIndex(step => step.status === 'active')
  const errorIndex = activeIndex >= 0 ? activeIndex : activeStepIndex
  steps.value = steps.value.map((step, index) => {
    if (success) return { ...step, status: 'done' }
    if (index === errorIndex) return { ...step, status: 'error' }
    return step.status === 'done' ? step : { ...step, status: 'waiting' }
  })
}

function setBatchProgress(completed: number, total: number): void {
  const ratio = total > 0 ? Math.min(1, completed / total) : 0
  const currentIndex = Math.min(
    steps.value.length - 1,
    Math.max(1, Math.floor(ratio * steps.value.length)),
  )
  steps.value = steps.value.map((step, index) => ({
    ...step,
    status: index < currentIndex ? 'done' : index === currentIndex ? 'active' : 'waiting',
  }))
}

function delay(milliseconds: number): Promise<void> {
  return new Promise(resolve => window.setTimeout(resolve, milliseconds))
}

async function runBatchWithProgress(formData: FormData): Promise<BatchResult> {
  let started: BatchTaskStarted
  try {
    started = await runBatchAsync(formData)
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : '未知错误'
    throw new Error(`批量任务提交失败：${message}`)
  }

  steps.value = steps.value.map((step, index) => ({
    ...step,
    status: index === 0 ? 'done' : index === 1 ? 'active' : 'waiting',
  }))
  runMessage.value = `批量任务已提交：0 / ${started.total}`

  let transientFailures = 0
  while (true) {
    await delay(1000)
    let task: BatchTaskStatus
    try {
      task = await getBatchTask(started.task_id)
      transientFailures = 0
    } catch (error: unknown) {
      transientFailures += 1
      if (transientFailures >= 6) {
        const message = error instanceof Error ? error.message : '未知错误'
        throw new Error(`查询批量任务失败：${message}`)
      }
      continue
    }

    const completed = task.completed || 0
    const total = task.total || started.total
    setBatchProgress(completed, total)
    runMessage.value = `批量处理中：${completed} / ${total}`

    if (task.status === 'completed') {
      if (task.batch_id == null) throw new Error('批量任务已完成，但未返回结果编号')
      return {
        batch_id: task.batch_id,
        total: task.total,
        success: task.success,
        failed: task.failed,
        results: task.results,
      }
    }
    if (task.status === 'failed') {
      throw new Error(task.error || '批量处理失败')
    }
  }
}

async function runPipeline(): Promise<void> {
  if (!selectedFiles.value.length || processing.value) return

  processing.value = true
  error.value = ''
  result.value = null
  batchResult.value = null
  activePanel.value = 'evidence'
  runState.value = 'active'
  runMessage.value = '正在运行检测流程...'

  try {
    const formData = new FormData()
    formData.append('method', method.value)

    if (singleImageMode.value) {
      startProgress()
      formData.append('file', selectedFiles.value[0])
      const data = await runSingle(formData)
      result.value = data
      runMessage.value = `检测完成，用时 ${data.pipeline_time_ms} ms`
    } else {
      steps.value = createSteps()
      steps.value[0].status = 'active'
      selectedFiles.value.forEach(file => formData.append('files', file, file.name))
      const data = await runBatchWithProgress(formData)
      batchResult.value = data
      runMessage.value = `批量完成：${data.success} 成功，${data.failed} 失败`
    }

    finishProgress(true)
    runState.value = 'done'
  } catch (requestError: unknown) {
    const message = requestError instanceof Error ? requestError.message : '未知错误'
    error.value = message
    runMessage.value = `检测失败：${message}`
    runState.value = 'error'
    finishProgress(false)
  } finally {
    processing.value = false
  }
}

onBeforeUnmount(() => {
  clearPreview()
  if (progressTimer) window.clearInterval(progressTimer)
})
</script>

<template>
  <div class="app-shell">
    <TopBar />

    <main>
      <section class="workspace" aria-label="检测工作台">
        <UploadPanel
          :files="selectedFiles"
          :processing="processing"
          :method="method"
          :message="runMessage"
          :run-state="runState"
          @update:method="method = $event"
          @files-selected="handleFiles"
          @run="runPipeline"
        />

        <SpecimenPanel
          :files="selectedFiles"
          :preview-url="previewUrl"
          :result="result"
          :processing="processing"
          :steps="steps"
          :pipeline-hint="pipelineHint"
        />

        <VerdictPanel
          :result="result"
          :batch-result="batchResult"
          :processing="processing"
          :error="error"
        />
      </section>

      <section class="lower-workspace" aria-label="检测证据与样本库">
        <div class="panel-tabs" role="tablist" aria-label="结果面板">
          <button
            class="panel-tab"
            :class="{ active: activePanel === 'evidence' }"
            role="tab"
            :aria-selected="activePanel === 'evidence'"
            type="button"
            @click="activePanel = 'evidence'"
          >
            检测证据
          </button>
          <button
            class="panel-tab"
            :class="{ active: activePanel === 'samples' }"
            role="tab"
            :aria-selected="activePanel === 'samples'"
            type="button"
            @click="activePanel = 'samples'"
          >
            样本库
          </button>
        </div>

        <EvidencePanel
          v-show="activePanel === 'evidence'"
          :result="result"
          :batch-result="batchResult"
          :processing="processing"
          :error="error"
        />
        <SampleLibrary
          v-show="activePanel === 'samples'"
          :active="activePanel === 'samples'"
        />
      </section>
    </main>

    <footer class="app-footer">
      <span>MFDet · 磁痕检验台</span>
      <span>自动判定仅供辅助，最终结论应由具备资质的检测人员复核</span>
    </footer>
  </div>
</template>
