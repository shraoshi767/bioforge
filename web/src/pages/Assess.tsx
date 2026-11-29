import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../api'
import Field, { type Answer } from '../components/Field'
import FloralAccent from '../components/FloralAccent'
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

function missingRequired(
  fields: FormField[],
  answers: Record<string, Answer>,
): Record<string, string> {
  const missing: Record<string, string> = {}
  for (const field of fields) {
    if (field.required_for.length === 0) continue
    const answer = answers[field.name]
    const emptyNumber = field.type === 'number'
      && (!answer || answer.unknown || !answer.text || answer.text.trim() === '')
    const emptyChoice = field.type !== 'number'
      && (!answer || answer.unknown || answer.value === undefined)
    if (emptyNumber || emptyChoice) {
      missing[field.name] = `Please answer "${field.label}" to calculate the estimates.`
    }
  }
  return missing
}

export default function Assess({ form, canSave }: { form: FormConfig; canSave: boolean }) {
  const [step, setStep] = useState(1)
  const [answers, setAnswers] = useState<Record<string, Answer>>({})
  const [save, setSave] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<Assessment | null>(null)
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
  }, [step, result])

  const restart = () => {
    setStep(1)
    setResult(null)
    setErrors({})
    setMessage('')
    // Old measurements must never carry into a new check.
    setAnswers({})
    setSave(true)
    prefill()
  }

  const submit = async () => {
    setBusy(true)
    setErrors({})
    setMessage('')
    const requiredErrors = missingRequired(fields, answers)
    if (Object.keys(requiredErrors).length > 0) {
      setBusy(false)
      setErrors(requiredErrors)
      setMessage('Complete the needed fields before calculating your risk estimates.')
      const first = form.sections.findIndex((s) =>
        s.fields.some((f) => requiredErrors[f.name]))
      if (first >= 0) setStep(first + 1)
      return
    }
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

  if (result) {
    return (
      <div className="assessment-results">
        <Result assessment={result} headingRef={heading} />
        <button type="button" onClick={restart}>Start a new check</button>
      </div>
    )
  }

  const section = form.sections[step - 1]
  const last = step === total
  const next = () => {
    if (last) void submit()
    else setStep(step + 1)
  }
  return (
    <div className="assessment form-page">
      <section className="form-page-heading" aria-labelledby="form-page-title">
        <Link className="back-home" to="/">← Back to start</Link>
        <p className="landing-eyebrow"><span aria-hidden="true">✦</span> Your guided check-in</p>
        <h1 id="form-page-title">Let's take this one step at a time.</h1>
        <p>Share what you know. If you are unsure about a question, you can say so.</p>
        <FloralAccent className="floral-accent floral-accent--form" />
      </section>
      <form className="card assessment-form" onSubmit={(e) => { e.preventDefault(); next() }} noValidate>
        <p className="progress"><span>Step {step} of {total}</span><span>{Math.round(step / total * 100)}% complete</span></p>
        <progress max={total} value={step} aria-label="Form progress" />
        <h2 ref={heading} tabIndex={-1}>{section.title}</h2>
        {section.fields.map((field) => (
          <Field key={field.name} field={field} answer={answers[field.name] ?? {}}
            error={errors[field.name]}
            onChange={(next) => setAnswers((a) => ({ ...a, [field.name]: next }))} />
        ))}
        {last && (
          <label className="check save-option">
            <input type="checkbox" checked={save && canSave} disabled={!canSave}
              onChange={(e) => setSave(e.target.checked)} />
            Save this assessment to my history
            {!canSave && ' (verify your email first)'}
          </label>
        )}
        {message && <p role="alert" className="error">{message}</p>}
        <div className="row form-actions">
          {step > 1 && (
            <button type="button" className="secondary" onClick={() => setStep(step - 1)}>Back</button>
          )}
          <button type="submit" disabled={busy}>
            {last ? (busy ? 'Working… this can take a minute' : 'See my results') : 'Next'}
          </button>
        </div>
      </form>
    </div>
  )
}
