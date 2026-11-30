import { useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import type {
  Assessment,
  Value,
  WhatIfCondition,
  WhatIfLever,
  WhatIfRequest,
  WhatIfResponse,
} from '../types'
import RiskCircle from './RiskCircle'

const BAND = { low: 'Low', medium: 'Medium', high: 'High' }
const BMI_RANGE = { low: 'Below overweight range', medium: 'Overweight range', high: 'Obesity range' }

function Condition({ condition, bmi }: {
  condition: WhatIfCondition
  bmi: WhatIfResponse['bmi']
}) {
  const measured = condition.kind === 'measured_bmi' && condition.status === 'ok' && bmi !== null
  const bandChip = (band: WhatIfCondition['baseline']['band']) => (
    <span className={`chip${band ? ` band-${band}` : ''}`}>
      {band
        ? condition.kind === 'measured_bmi'
          ? BMI_RANGE[band]
          : `${BAND[band]} risk`
        : 'No estimate'}
    </span>
  )

  return (
    <article className={`card whatif-condition${condition.band_changed ? ' band-changed' : ''}`}>
      <h3>{condition.name}</h3>
      <div className="whatif-comparison">
        <div>
          <p>Now</p>
          <RiskCircle
            probability={condition.baseline.probability}
            band={condition.baseline.band}
            bmi={measured ? bmi.baseline : null}
            animate
          />
          {bandChip(condition.baseline.band)}
        </div>
        <div>
          <p>What if</p>
          <RiskCircle
            probability={condition.simulated.probability}
            band={condition.simulated.band}
            bmi={measured ? bmi.simulated : null}
            animate
          />
          {bandChip(condition.simulated.band)}
        </div>
      </div>
      <p>{condition.sentence}</p>
      {condition.value_rule_note && <p>{condition.value_rule_note}</p>}
      {condition.badges.length > 0 && (
        <p className="badges">
          {condition.badges.map((badge) => <span className="badge" key={badge}>{badge}</span>)}
        </p>
      )}
    </article>
  )
}

function Lever({
  lever,
  value,
  bmi,
  onChange,
}: {
  lever: WhatIfLever
  value: Value | null
  bmi: number | null
  onChange: (field: string, value: Value) => void
}) {
  const id = `whatif-${lever.id}`

  if (lever.kind === 'slider') {
    const number = typeof value === 'number' ? value : lever.min ?? 0
    return (
      <div className="field">
        <label htmlFor={id}>{lever.label}{lever.unit ? ` (${lever.unit})` : ''}</label>
        <input
          id={id}
          type="range"
          min={lever.min}
          max={lever.max}
          step={lever.step}
          value={number}
          aria-valuetext={`${number} ${lever.unit ?? ''}`}
          onChange={(event) => onChange(lever.form_field, Number(event.target.value))}
        />
        <output htmlFor={id}>{number} {lever.unit}</output>
        {lever.id === 'weight' && bmi !== null && (
          <p className="whatif-bmi">Resulting BMI: {bmi.toFixed(1)}</p>
        )}
      </div>
    )
  }

  if (lever.kind === 'toggle') {
    return (
      <fieldset className="field">
        <legend>{lever.label}</legend>
        <div className="options">
          {[
            { value: true, label: 'Yes' },
            { value: false, label: 'No' },
          ].map((option) => (
            <label className="check" key={String(option.value)}>
              <input
                type="radio"
                name={id}
                checked={value === option.value}
                onChange={() => onChange(lever.form_field, option.value)}
              />
              {option.label}
            </label>
          ))}
        </div>
      </fieldset>
    )
  }

  return (
    <div className="field">
      <label htmlFor={id}>{lever.label}</label>
      <select
        id={id}
        value={typeof value === 'string' ? value : ''}
        onChange={(event) => onChange(lever.form_field, event.target.value)}
      >
        <option value="" disabled>Choose an option</option>
        {lever.options?.map((option) => (
          <option value={option.value} key={option.value}>{option.label}</option>
        ))}
      </select>
    </div>
  )
}

export default function WhatIf({ assessment }: { assessment: Assessment }) {
  const [response, setResponse] = useState<WhatIfResponse | null>(null)
  const [changes, setChanges] = useState<Record<string, Value>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError('')
    const timer = window.setTimeout(async () => {
      try {
        const body: WhatIfRequest = {
          acute_symptoms: [],
          inputs: assessment.inputs,
          units: {},
          changes,
        }
        const result = await api<WhatIfResponse>('/whatif', {
          method: 'POST',
          body,
          signal: controller.signal,
        })
        if (!controller.signal.aborted) setResponse(result)
      } catch (reason) {
        if (!controller.signal.aborted) {
          setError(reason instanceof ApiError ? reason.message : 'Something went wrong.')
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false)
      }
    }, 150)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [assessment.inputs, changes, retry])

  const changeValue = (field: string, value: Value) => {
    setChanges((current) => ({ ...current, [field]: value }))
  }

  const useSuggestion = (field: string, value: Value) => setChanges({ [field]: value })

  return (
    <section className="card whatif-panel" aria-labelledby="whatif-title" aria-busy={loading}>
      <h2 id="whatif-title">What if my answers were different?</h2>
      <div className="whatif-advice">
        <p className="eyebrow">Doctor-visit advice</p>
        <p>{assessment.overall_visit_text}</p>
        <ul>{assessment.overall_visit_reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
      </div>
      {response && <p>{response.explainer}</p>}
      {loading && <p role="status">Updating…</p>}
      {error && (
        <div role="alert">
          <p>{error}</p>
          <button type="button" className="secondary" onClick={() => setRetry((value) => value + 1)}>
            Retry
          </button>
        </div>
      )}
      {response && (
        <>
          <div className="whatif-layout">
            <section className="whatif-controls" aria-label="What-if controls">
              <h3>Answers to change</h3>
              {response.levers.map((lever) => (
                <Lever
                  key={lever.id}
                  lever={lever}
                  value={lever.form_field in changes ? changes[lever.form_field] : lever.current}
                  bmi={response.bmi?.simulated ?? null}
                  onChange={changeValue}
                />
              ))}
              {response.levers.length === 0 && (
                <p>No changeable answers are available for this profile.</p>
              )}
              <button type="button" className="secondary" onClick={() => setChanges({})}>
                Reset to my answers
              </button>
            </section>
            <div className="whatif-results">
              {response.conditions.map((condition) => (
                <Condition key={condition.disease} condition={condition} bmi={response.bmi} />
              ))}
            </div>
          </div>
          <div className="sr-only" aria-live="polite">
            {response.conditions.map((condition) => condition.sentence).join(' ')}
          </div>
          {!!response.suggestions?.length && (
            <section className="whatif-suggestions" aria-label="Biggest estimate shifts">
              <h3>Try the biggest shift</h3>
              {response.suggestions.map((suggestion) => (
                <button
                  type="button"
                  className="secondary"
                  key={suggestion.id}
                  onClick={() => useSuggestion(
                    suggestion.change.field,
                    suggestion.change.value,
                  )}
                >
                  {suggestion.sentence}
                </button>
              ))}
            </section>
          )}
        </>
      )}
    </section>
  )
}
