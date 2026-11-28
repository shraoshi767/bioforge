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
  factors: { label: string; direction: 'raises' | 'lowers' }[]
  message: string | null
  flags: Record<string, boolean>
  prototype_only: boolean
  population_caveat: boolean
  unverified_guideline: boolean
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
  flags: { urgent: boolean }
  model_bundle_version: string
  guideline_version: string
}

export interface Summary {
  id: string
  created_at: string
  overall_visit_level: Level
  overall_visit_text: string
  urgent: boolean
  results: { disease: string; name: string; band: Band | null; status: Status }[]
}
