export type Tone = '' | 'green' | 'yellow' | 'red' | 'blue'
export type DefectMethod = 'resnet' | 'clip' | 'both'
export type RunState = '' | 'active' | 'done' | 'error'
export type PanelName = 'evidence' | 'samples'
export type StepStatus = 'waiting' | 'active' | 'done' | 'error'

export interface PipelineUiStep {
  id: string
  label: string
  status: StepStatus
}
