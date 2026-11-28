import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api'
import EmergencyPanel from '../components/EmergencyPanel'
import Field, { type Answer } from '../components/Field'
import Result from '../components/Result'
import type { Assessment, FormConfig, FormField, Value } from '../types'

function payload(fields: FormField[], answers: Record<string, Answer>) {
  const inputs: Record<string, Value> = {}
  const units: Record<string, string> = {}
  for (const field of fields) {
    const answer = answers[field.name]
    if (!answer || answer.unknown) continue
    if (field.type === 'number') {
      if (answer.text === undefined || answer.text.trim() === '') continue
      inputs[field.name] = Number(answer.text)
      if (field.units) units[field.name] = answer.unit ?? field.units[0]
    } else if (answer.value !== undefined) {
      inputs[field.name] = answer.value
    }
  }
  return { inputs, units }
}

export default function Assess({ form, canSave }: { form: FormConfig; canSave: boolean }) {
  const [step, setStep] = useState(0)
  const [symptoms, setSymptoms] = useState<string[]>([])
  const [noSymptoms, setNoSymptoms] = useState(false)
  const [answers, setAnswers] = useState<Record<string, Answer>>({})
  const [save, setSave] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<Assessment | null>(null)
  const [urgent, setUrgent] = useState(false)
  const heading = useRef<HTMLHeadingElement>(null)
  const fields = form.sections.flatMap((s) => s.fields)
  const total = form.sections.length

  // Prefill stable answers from the latest saved record.
  const prefill = useCallback(() => {
    api<{ inputs: Record<string, Value> }>('/me/prefill')
      .then(({ inputs }) => {
        setAnswers((current) => {
          const next = { ...current }
          for (const [name, value] of Object.entries(inputs)) {
            if (next[name]) continue
            next[name] = typeof value === 'number' ? { text: String(value) } : { value }
          }
          return next
        })
      })
      .catch(() => undefined) // prefill is a convenience only
  }, [])

  useEffect(prefill, [prefill])

  useEffect(() => {
    heading.current?.focus()
    window.scrollTo(0, 0)
  }, [step, result, urgent])

  const restart = () => {
    setStep(0)
    setSymptoms([])
    setNoSymptoms(false)
    setResult(null)
    setUrgent(false)
    setErrors({})
    setMessage('')
    // Old measurements must never carry into a new check.
    setAnswers({})
    setSave(true)
    prefill()
  }

  const sendUrgent = async () => {
    setUrgent(true) // the emergency message shows at once, before any network call
    try {
      setResult(await api<Assessment>('/assess', {
        method: 'POST',
        body: { acute_symptoms: symptoms, save },
      }))
    } catch {
      setMessage('This could not be recorded. Please act on the advice above now.')
    }
  }

  const submit = async () => {
    setBusy(true)
    setErrors({})
    setMessage('')
    try {
      setResult(await api<Assessment>('/assess', {
        method: 'POST',
        body: { acute_symptoms: [], ...payload(fields, answers), save: save && canSave },
      }))
    } catch (e) {
      const error = e as ApiError
      const byField = Object.fromEntries(
        (error.fields || []).map((f) => [f.field.replace(/^inputs\./, ''), f.message]),
      )
      setErrors(byField)
      setMessage(error.message)
      const first = form.sections.findIndex((s) => s.fields.some((f) => byField[f.name]))
      if (first >= 0) setStep(first + 1)
    } finally {
      setBusy(false)
    }
  }

  if (urgent) {
    return (
      <div>
        <EmergencyPanel emergency={form.emergency} headingRef={heading} />
        {result && (
          <p>{result.saved ? 'This has been saved to your history.' : 'This was not saved.'}</p>
        )}
        {message && <p role="alert">{message}</p>}
        <button type="button" className="secondary" onClick={restart}>Start again</button>
      </div>
    )
  }

  if (result) {
    return (
      <div>
        <Result assessment={result} headingRef={heading} />
        <button type="button" onClick={restart}>Start a new check</button>
      </div>
    )
  }

  if (step === 0) {
    const toggle = (id: string, on: boolean) => {
      setNoSymptoms(false)
      setSymptoms((s) => (on ? [...s, id] : s.filter((x) => x !== id)))
    }
    return (
      <div className="card">
        <h1 ref={heading} tabIndex={-1}>First: is anything urgent right now?</h1>
        <fieldset>
          <legend>Are you having any of these at the moment?</legend>
          {form.acute_symptoms.map((symptom) => (
            <label className="check" key={symptom.id}>
              <input type="checkbox" checked={symptoms.includes(symptom.id)}
                onChange={(e) => toggle(symptom.id, e.target.checked)} />
              {symptom.label}
            </label>
          ))}
          <label className="check">
            <input type="checkbox" checked={noSymptoms}
              onChange={(e) => { setNoSymptoms(e.target.checked); setSymptoms([]) }} />
            None of these
          </label>
        </fieldset>
        <button type="button" disabled={!symptoms.length && !noSymptoms}
          onClick={() => (symptoms.length ? void sendUrgent() : setStep(1))}>
          Continue
        </button>
      </div>
    )
  }

  const section = form.sections[step - 1]
  const last = step === total
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); if (last) void submit(); else setStep(step + 1) }}
      noValidate>
      <p className="progress">Step {step} of {total}</p>
      <progress max={total} value={step} aria-label="Form progress" />
      <h1 ref={heading} tabIndex={-1}>{section.title}</h1>
      {section.fields.map((field) => (
        <Field key={field.name} field={field} answer={answers[field.name] ?? {}}
          error={errors[field.name]}
          onChange={(next) => setAnswers((a) => ({ ...a, [field.name]: next }))} />
      ))}
      {last && (
        <label className="check">
          <input type="checkbox" checked={save && canSave} disabled={!canSave}
            onChange={(e) => setSave(e.target.checked)} />
          Save this assessment to my history
          {!canSave && ' (verify your email first)'}
        </label>
      )}
      {message && <p role="alert" className="error">{message}</p>}
      <div className="row">
        <button type="button" className="secondary" onClick={() => setStep(step - 1)}>Back</button>
        <button type="submit" disabled={busy}>
          {last ? (busy ? 'Working… this can take a minute' : 'See my results') : 'Next'}
        </button>
      </div>
    </form>
  )
}
