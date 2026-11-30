import { useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import type { Assessment, InsightsResponse } from '../types'

const KIND = {
  unlocks: 'Needed for an estimate',
  spread: 'Could change an estimate',
  measurement: 'Checked by the rules',
}

/** Most useful next answer (feature 1) and answers linked to several conditions (feature 3). */
export default function Insights({ assessment }: { assessment: Assessment }) {
  const [data, setData] = useState<InsightsResponse | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    setData(null)
    setError('')
    api<InsightsResponse>('/insights', {
      method: 'POST',
      body: { acute_symptoms: [], inputs: assessment.inputs, units: {} },
      signal: controller.signal,
    })
      .then((result) => { if (!controller.signal.aborted) setData(result) })
      .catch((reason) => {
        if (!controller.signal.aborted) {
          setError(reason instanceof ApiError ? reason.message : 'Something went wrong.')
        }
      })
    return () => controller.abort()
  }, [assessment.inputs])

  if (error) return <p className="note" role="alert">Extra guidance is not available: {error}</p>
  if (!data || data.urgent) return null
  if (!data.next_answers.length && !data.shared_levers.length) return null

  return (
    <section className="card insights-panel" aria-labelledby="insights-title">
      <h2 id="insights-title">Make this check more useful</h2>
      {data.next_answers.length > 0 && (
        <>
          <h3>Most useful next answers</h3>
          <ol className="insight-list">
            {data.next_answers.map((item) => (
              <li key={item.fields.join('+')}>
                <span className="chip">{KIND[item.kind]}</span>
                <strong>{item.label.charAt(0).toUpperCase() + item.label.slice(1)}</strong>
                <p>{item.sentence}</p>
                {item.prototype_only && <p className="help">This estimate is prototype-grade.</p>}
              </li>
            ))}
          </ol>
        </>
      )}
      {data.shared_levers.length > 0 && (
        <>
          <h3>Answers linked to several conditions</h3>
          {data.explainer && <p className="help">{data.explainer}</p>}
          <ul className="insight-list">
            {data.shared_levers.map((lever) => (
              <li key={lever.id}>
                <span className="chip">
                  Lower for {lever.lower_count} of {lever.scored_count}
                </span>
                <p>{lever.sentence}</p>
                {lever.bmi_note && <p className="help">{lever.bmi_note}</p>}
                <ul className="lever-shifts">
                  {lever.conditions.map((c) => (
                    <li key={c.disease}>
                      {c.name}: about {c.baseline} → {c.simulated} in 100
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
