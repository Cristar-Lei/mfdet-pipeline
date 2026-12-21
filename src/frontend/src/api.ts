import type {
  ApiErrorResponse,
  BatchItemDetails,
  BatchResult,
  BatchTaskStarted,
  BatchTaskStatus,
  GalleryResponse,
  PipelineResult,
} from './types/api'

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

async function readError(response: Response): Promise<never> {
  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    const data: unknown = await response.json().catch(() => ({}))
    if (isRecord(data)) {
      const apiError = data as ApiErrorResponse
      throw new Error(apiError.error || apiError.message || `请求失败 (${response.status})`)
    }
  }
  const text = await response.text().catch(() => '')
  throw new Error(text || response.statusText || `请求失败 (${response.status})`)
}

async function requestJson<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, options)
  if (!response.ok) await readError(response)
  const data: unknown = await response.json()
  if (isRecord(data) && typeof data.error === 'string' && data.error) {
    throw new Error(data.error)
  }
  return data as T
}

export function runSingle(formData: FormData): Promise<PipelineResult> {
  return requestJson<PipelineResult>('/api/pipeline', {
    method: 'POST',
    body: formData,
  })
}

export function runBatch(formData: FormData): Promise<BatchResult> {
  return requestJson<BatchResult>('/api/pipeline/batch', {
    method: 'POST',
    body: formData,
  })
}

export function runBatchAsync(formData: FormData): Promise<BatchTaskStarted> {
  return requestJson<BatchTaskStarted>('/api/pipeline/batch/async', {
    method: 'POST',
    body: formData,
  })
}

export function getBatchTask(taskId: string): Promise<BatchTaskStatus> {
  return requestJson<BatchTaskStatus>(`/api/pipeline/task/${taskId}`)
}

export function getBatchItem(batchId: number, index: number): Promise<BatchItemDetails> {
  return requestJson<BatchItemDetails>(`/api/batch/item/${batchId}/${index}`)
}

export function getGallery(): Promise<GalleryResponse> {
  return requestJson<GalleryResponse>('/api/gallery/sample')
}

function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export async function downloadUrl(url: string, filename: string): Promise<void> {
  const response = await fetch(url)
  if (!response.ok) await readError(response)
  saveBlob(await response.blob(), filename)
}

export async function downloadPost(
  url: string,
  payload: unknown,
  filename: string,
): Promise<void> {
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!response.ok) await readError(response)
  saveBlob(await response.blob(), filename)
}

export function downloadJson(payload: unknown, filename: string): Promise<void> {
  return downloadPost('/api/download/json', payload, filename)
}

export function downloadImage(base64: string, filename: string): Promise<void> {
  return downloadPost('/api/download/image', { base64, filename }, filename)
}

export function downloadBatchZip(batchId: number): Promise<void> {
  return downloadUrl(`/api/download/zip/${batchId}`, 'detection_reports.zip')
}

export function downloadGalleryZip(): Promise<void> {
  return downloadUrl('/api/download/gallery/zip', 'gallery_samples.zip')
}
