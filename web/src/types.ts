export type Level = 'emergency' | 'prompt' | 'soon' | 'routine'
export type Band = 'low' | 'medium' | 'high'
export type Status = 'ok' | 'insufficient_data' | 'model_unavailable' | 'under_care'
export type Value = string | number | boolean | string[]

export interface FormField {
  name: string
  type: 'number' | 'select' | 'boolean' | 'multiselect'
  label: string
  help?: string
  unit?: string
  units?: string[]
  min?: number
  max?: number
  integer?: boolean
  unknown_allowed?: boolean
  options?: { value: string | number; label: string }[]
  required_for: string[]
}

export interface Emergency {
  message: string
  numbers: { number: string; label: string }[]
  verified: boolean
}

export interface FormConfig {
  acute_symptoms: { id: string; label: string }[]
  sections: { id: string; title: string; fields: FormField[] }[]
  emergency: Emergency
  disclaimer: string
  consent_version: string
  auth_enabled: boolean
}

export interface Me {
  consented: boolean
  consent_version: string
  email_verified: boolean
}

export interface DiseaseResult {
  disease: string
  name: string
  status: Status
  band: Band | null
  probability: number | null
  scoring_path: string
  bmi?: number | null // set when obesity is judged from measured BMI (scoring_path measured_bmi)
  factors: { label: string; direction: 'raises' | 'lowers' }[]
  message: string | null
  flags: Record<string, boolean>
  prototype_only: boolean
  population_caveat: boolean
  unverified_guideline: boolean
  peer?: Peer | null
}

export interface Peer {
  percentile: number
  group: string
  n: number
  sentence: string
  note: string | null
}

export interface ConsistencyWarning {
  id: string
  fields: string[]
  message: string
}

export interface Check {
  id: string
  name: string
  reason: string
  guideline: string
  citation: string
  verified: boolean
}

export interface Assessment {
  id: string | null
  created_at: string
  inputs: Record<string, Value>
  saved?: boolean
  not_saved_reason?: string | null
  overall_visit_level: Level
  overall_visit_text: string
  overall_visit_reasons: string[]
  results: DiseaseResult[]
  suggested_checks: Check[]
  notes: string[]
  report: { text: string; generator: 'gemma' | 'template' }
  disclaimer: string
  emergency: Emergency | null
  consistency?: ConsistencyWarning[]
  flags: { urgent: boolean }
  model_bundle_version: string
  guideline_version: string
}

export interface WhatIfRequest {
  acute_symptoms: string[]
  inputs: Record<string, Value>
  units: Record<string, string>
  changes: Record<string, Value>
}

export interface WhatIfLever {
  id: string
  form_field: string
  label: string
  kind: 'slider' | 'toggle' | 'choice'
  current: Value | null
  min?: number
  max?: number
  step?: number
  unit?: string
  options?: { value: string; label: string }[]
  affects: string[]
}

export interface WhatIfCondition {
  disease: string
  name: string
  kind: 'model' | 'measured_bmi'
  status: 'ok' | 'not_applicable'
  baseline: { band: Band | null; probability: number | null }
  simulated: { band: Band | null; probability: number | null }
  delta_points: number | null
  band_changed: boolean
  direction: 'lower' | 'higher' | 'about_the_same'
  affected_by_changes: boolean
  sentence: string
  value_rule_note: string | null
  badges: string[]
}

export interface WhatIfSuggestion {
  id: string
  change: { field: string; value: Value }
  condition: string
  delta_points: number
  sentence: string
}

export interface WhatIfResponse {
  model_bundle_version: string
  guideline_version: string
  bmi: { baseline: number; simulated: number } | null
  levers: WhatIfLever[]
  conditions: WhatIfCondition[]
  suggestions?: WhatIfSuggestion[]
  explainer: string
  disclaimer: string
}

export interface Summary {
  id: string
  created_at: string
  overall_visit_level: Level
  overall_visit_text: string
  urgent: boolean
  results: { disease: string; name: string; band: Band | null; status: Status }[]
}

export interface NextAnswer {
  kind: 'unlocks' | 'spread' | 'measurement'
  field: string
  fields: string[]
  label: string
  diseases: string[]
  sentence: string
  spread_points?: number
  band_can_change?: boolean
  prototype_only?: boolean
}

export interface SharedLever {
  id: string
  change: { field: string; value: Value }
  lower_count: number
  scored_count: number
  conditions: {
    disease: string
    name: string
    baseline: string
    simulated: string
    delta_points: number
    band_before: Band | null
    band_after: Band | null
  }[]
  sentence: string
  bmi_note: string | null
}

export interface InsightsResponse {
  model_bundle_version?: string
  next_answers: NextAnswer[]
  shared_levers: SharedLever[]
  explainer?: string
  urgent: boolean
}

export interface AnswerChange {
  field: string
  label: string
  before: string
  after: string
}

export interface ChangesResponse {
  previous: {
    id: string
    created_at: string
    overall_visit_level: Level | null
    overall_visit_text: string | null
  } | null
  current?: { id: string; created_at: string; overall_visit_text: string | null }
  same_model_version?: boolean
  version_note?: string | null
  inputs_changed?: AnswerChange[]
  diseases?: {
    disease: string
    name: string
    delta_points: number | null
    band_changed: boolean
    drivers: AnswerChange[]
    sentences: string[]
  }[]
}
