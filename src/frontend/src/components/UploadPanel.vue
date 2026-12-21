<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { formatFileSize } from '../constants'
import type { DefectMethod, RunState } from '../types/ui'

interface Props {
  files: File[]
  processing: boolean
  method: DefectMethod
  message: string
  runState: RunState
}

interface FileSystemReader {
  readEntries: (
    success: (entries: FileSystemEntryLike[]) => void,
    error?: (error: DOMException) => void,
  ) => void
}

interface FileSystemEntryLike {
  isFile: boolean
  isDirectory: boolean
  name: string
  file: (
    success: (file: File) => void,
    error?: (error: DOMException) => void,
  ) => void
  createReader: () => FileSystemReader
}

interface DataTransferItemWithEntry {
  webkitGetAsEntry?: () => FileSystemEntryLike | null
}

const props = defineProps<Props>()
const emit = defineEmits<{
  'update:method': [value: DefectMethod]
  'files-selected': [files: File[]]
  run: []
}>()

const fileInput = ref<HTMLInputElement | null>(null)
const folderInput = ref<HTMLInputElement | null>(null)
const dragover = ref(false)

onMounted(() => {
  folderInput.value?.setAttribute('webkitdirectory', '')
  folderInput.value?.setAttribute('directory', '')
})

const isImage = (file: File): boolean => (
  /\.(jpe?g|png|bmp|tiff?)$/i.test(file.name) || file.type.startsWith('image/')
)
const isArchive = (file: File): boolean => /\.(zip|tar|gz|tgz)$/i.test(file.name)

const summary = computed<string>(() => {
  if (!props.files.length) return '尚未选择文件，可上传单张图像或批量文件。'
  if (props.files.length === 1) {
    const file = props.files[0]
    return `${file.name} · ${formatFileSize(file.size)}`
  }
  const imageCount = props.files.filter(isImage).length
  const archiveCount = props.files.filter(isArchive).length
  const total = props.files.reduce((sum, file) => sum + file.size, 0)
  const parts = []
  if (imageCount) parts.push(`${imageCount} 张图像`)
  if (archiveCount) parts.push(`${archiveCount} 个压缩包`)
  return `共 ${props.files.length} 个文件：${parts.join('、') || '待识别文件'} · ${formatFileSize(total)}`
})

const previewFiles = computed<File[]>(() => props.files.slice(0, 4))
const moreCount = computed<number>(() => Math.max(0, props.files.length - previewFiles.value.length))
const runDisabled = computed<boolean>(() => !props.files.length || props.processing)

function chooseFiles(): void {
  if (props.processing) return
  fileInput.value?.click()
}

function chooseFolder(): void {
  if (props.processing) return
  folderInput.value?.click()
}

function emitFiles(files: FileList | File[] | null | undefined): void {
  const list = Array.from(files ?? []).filter((file): file is File => Boolean(file))
  if (list.length) emit('files-selected', list)
}

function onFileInput(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  emitFiles(target.files)
  target.value = ''
}

function onFolderInput(event: Event): void {
  onFileInput(event)
}

function onMethodChange(event: Event): void {
  const target = event.target
  if (target instanceof HTMLSelectElement) {
    emit('update:method', target.value as DefectMethod)
  }
}

function readFileEntry(entry: FileSystemEntryLike): Promise<File> {
  return new Promise<File>((resolve, reject) => {
    entry.file(file => resolve(file), reject)
  })
}

async function readDirectoryEntries(reader: FileSystemReader): Promise<FileSystemEntryLike[]> {
  const entries: FileSystemEntryLike[] = []
  while (true) {
    const batch = await new Promise<FileSystemEntryLike[]>((resolve, reject) => {
      reader.readEntries(resolve, reject)
    })
    if (!batch.length) return entries
    entries.push(...batch)
  }
}

async function traverseEntry(entry: FileSystemEntryLike): Promise<File[]> {
  if (entry.isFile) {
    return [await readFileEntry(entry)]
  }
  if (entry.isDirectory) {
    const entries = await readDirectoryEntries(entry.createReader())
    const nested = await Promise.all(entries.map(traverseEntry))
    return nested.flat()
  }
  return []
}

async function onDrop(event: DragEvent): Promise<void> {
  dragover.value = false
  if (props.processing) return
  const items = Array.from(event.dataTransfer?.items || [])
  const entries = items
    .map(item => {
      const extended = item as unknown as DataTransferItemWithEntry
      return typeof extended.webkitGetAsEntry === 'function'
        ? extended.webkitGetAsEntry()
        : null
    })
    .filter((entry): entry is FileSystemEntryLike => entry !== null)

  if (entries.length) {
    const nested = await Promise.all(entries.map(traverseEntry))
    emitFiles(nested.flat())
    return
  }
  emitFiles(event.dataTransfer?.files)
}
</script>

<template>
  <section class="intake-panel" aria-labelledby="intake-title">
    <div class="panel-head">
      <span class="section-kicker">检测输入</span>
      <h1 id="intake-title">选择待检试样</h1>
    </div>

    <div
      class="upload-zone"
      :class="{ dragover, 'has-files': files.length, 'is-disabled': processing }"
      role="button"
      :tabindex="processing ? -1 : 0"
      :aria-disabled="processing"
      aria-label="选择图像、文件夹或压缩包"
      @click="chooseFiles"
      @keydown.enter.prevent="chooseFiles"
      @keydown.space.prevent="chooseFiles"
      @dragenter.prevent="dragover = true"
      @dragover.prevent="dragover = true"
      @dragleave.prevent="dragover = false"
      @drop.prevent="onDrop"
    >
      <div class="upload-glyph" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="square">
          <path d="M12 16V4m0 0L8 8m4-4 4 4" />
          <path d="M5 14v5h14v-5" />
        </svg>
      </div>
      <div class="upload-copy">
        <strong>拖入图像、文件夹或压缩包</strong>
        <span>也可以从本地选择文件或整个文件夹</span>
      </div>
      <div class="file-actions">
        <button type="button" :disabled="processing" @click.stop="chooseFiles">选择文件</button>
        <button type="button" :disabled="processing" @click.stop="chooseFolder">选择文件夹</button>
      </div>
      <div class="upload-formats">JPG · PNG · BMP · TIFF · ZIP · TAR.GZ</div>
    </div>

    <input
      ref="fileInput"
      type="file"
      hidden
      multiple
      accept=".jpg,.jpeg,.png,.bmp,.tif,.tiff,.zip,.tar,.gz,.tgz"
      @change="onFileInput"
    />
    <input
      ref="folderInput"
      type="file"
      hidden
      multiple
      @change="onFolderInput"
    />

    <div class="file-summary" :class="{ 'has-file': files.length }">{{ summary }}</div>

    <div v-if="files.length" class="file-preview-list" aria-label="已选择的文件">
      <span v-for="file in previewFiles" :key="`${file.name}-${file.size}`" class="file-chip">
        {{ file.name }}
      </span>
      <span v-if="moreCount" class="file-chip more">另有 {{ moreCount }} 个文件</span>
    </div>

    <div class="field">
      <label class="field-label" for="method-select">分类模型</label>
      <div class="select-wrap">
        <select
          id="method-select"
          :value="method"
          :disabled="processing"
          @change="onMethodChange"
        >
          <option value="resnet">ResNet-50 微调（推荐）</option>
          <option value="both" disabled>CLIP + ResNet 对比（需自行安装 CLIP）</option>
          <option value="clip" disabled>CLIP 零样本（需自行安装 CLIP）</option>
        </select>
      </div>
      <p class="field-help">ResNet-50 权重已随镜像提供；CLIP 为可选组件。</p>
    </div>

    <button class="run-button" type="button" :disabled="runDisabled" @click="emit('run')">
      <span>{{ processing ? '正在检测' : '开始检测' }}</span>
      <small>{{ processing ? '请保持页面开启' : '运行 Gateway 与五阶段 Skills 流程' }}</small>
    </button>

    <div class="run-status" aria-live="polite">
      <span class="status-light" :class="runState" />
      <span>{{ message }}</span>
    </div>
  </section>
</template>
