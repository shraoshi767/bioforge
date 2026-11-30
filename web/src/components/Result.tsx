import type { Ref } from 'react'
import type { Assessment, DiseaseResult } from '../types'
import Changes from './Changes'
import ConsistencyWarnings from './ConsistencyWarnings'
import EmergencyPanel from './EmergencyPanel'
import Insights from './Insights'
import Markdown from './Markdown'
import RiskCircle from './RiskCircle'
import WhatIf from './WhatIf'

const BAND = { low: 'Low', medium: 'Medium', high: 'High' }
const BMI_RANGE = { low: 'Below overweight range', medium: 'Overweight range', high: 'Obesity range' }
const STATUS = {
  ok: '',
  insufficient_data: 'Not enough information',
  model_unavailable: 'Estimate not available',
  under_care: 'Already reported',
}
const NOT_SAVED: Record<string, string> = {
  not_requested: 'This check was not saved, as you chose.',
  email_not_verified: 'This check was not saved because your email is not verified yet.',
  consent_required: 'This check was not saved.',
  storage_error: 'This check could not be saved.',
}

function Card({ result }: { result: DiseaseResult }) {
  const badges: string[] = []
  if (result.status === 'ok') {
    if (result.prototype_only) badges.push('prototype-grade')
    if (result.population_caveat) badges.push('non-Indian data')
    if (result.flags.prevalence_caveat) badges.push('relative bands only')
    if (result.flags.moderate_confidence || result.flags.low_confidence) {
      badges.push('limited data')
    }
    if (result.flags.limited_model) badges.push('limited model')
  }
  if (result.status === 'insufficient_data') badges.push('not enough information')
  if (result.unverified_guideline) badges.push('unverified guideline')
  return (
    <article className="card disease">
      <div className="summary">
        <RiskCircle probability={result.probability} band={result.band} bmi={result.bmi ?? null} />
        <div>
          <h3>{result.name}</h3>
          {result.status === 'ok' && result.band && result.bmi != null ? (
            <span className={`chip band-${result.band}`}>
              Measured BMI {result.bmi.toFixed(1)} · {BMI_RANGE[result.band]}
            </span>
          ) : result.status === 'ok' && result.band ? (
            <span className={`chip band-${result.band}`}>
              {result.probability !== null
                ? `${(result.probability * 100).toFixed(1).replace(/\.0$/, '')}% profile estimate · `
                : ''}
              {BAND[result.band]} risk
            </span>
          ) : (
            <span className="chip">{STATUS[result.status]}</span>
          )}
        </div>
      </div>
      {result.message && <p>{result.message}</p>}
      {result.status === 'ok' && result.peer && (
        <p className="peer" title={result.peer.note ?? undefined}>{result.peer.sentence}</p>
      )}
      {result.factors.length > 0 && (
        <>
          <p>Factors that contributed to this estimate:</p>
          <ul className="factors">
            {result.factors.map((f) => (
              <li key={f.label}>
                <span aria-hidden="true">{f.direction === 'raises' ? '▲' : '▼'}</span> {f.label}
                <em> ({f.direction === 'raises' ? 'raises' : 'lowers'} it)</em>
              </li>
            ))}
          </ul>
        </>
      )}
      {badges.length > 0 && (
        <p className="badges">{badges.map((b) => <span className="badge" key={b}>{b}</span>)}</p>
      )}
    </article>
  )
}

export default function Result({ assessment: a, headingRef, live = false }: {
  assessment: Assessment
  headingRef?: Ref<HTMLHeadingElement>
  live?: boolean
}) {
  return (
    <div className="result-page">
      <p className="kicker">// Your health snapshot</p>
      {a.emergency ? (
        <EmergencyPanel emergency={a.emergency} headingRef={headingRef} />
      ) : (
        <section className={`level level-${a.overall_visit_level}`}>
          <p className="eyebrow">Should I visit a doctor?</p>
          <h1 ref={headingRef} tabIndex={-1}>{a.overall_visit_text}</h1>
          <ul>{a.overall_visit_reasons.map((r) => <li key={r}>{r}</li>)}</ul>
        </section>
      )}
      <ConsistencyWarnings warnings={a.consistency} />
      {a.saved === false && a.not_saved_reason && (
        <p className="note">{NOT_SAVED[a.not_saved_reason]}</p>
      )}
      <p className="disclaimer"><strong>{a.disclaimer}</strong></p>
      {a.id && !a.emergency && <Changes id={a.id} />}
      {a.results.length > 0 && (
        <>
          <h2>Your five conditions</h2>
          <p className="help">
            Each circle shows the share of people with similar answers in that condition&apos;s
            data who had it. It is not a diagnosis or a forecast, and the data is mostly not from
            India. The low, medium and high cut-offs differ between conditions. Obesity is
            different: its circle shows the BMI from your height and weight, judged against the
            ranges used for Asian Indians.
          </p>
          <div className="grid">{a.results.map((r) => <Card key={r.disease} result={r} />)}</div>
          {live && !a.emergency && a.results.some((result) => result.status === 'ok') && (
            <WhatIf assessment={a} />
          )}
          {live && !a.emergency && <Insights assessment={a} />}
        </>
      )}
      {a.suggested_checks.length > 0 && (
        <>
          <h2>Suggested checks</h2>
          {a.suggested_checks.map((c) => (
            <article className="card" key={c.id}>
              <h3>{c.name}</h3>
              <p>{c.reason}</p>
              <p><strong>Guideline:</strong> {c.guideline}</p>
              <details><summary>Citation</summary><p>{c.citation}</p></details>
            </article>
          ))}
        </>
      )}
      <section className="card report-card">
        <h2>Your report</h2>
        <p className="help">
          {a.report.generator === 'gemma'
            ? 'Wording written by the Gemma language model from the results above, then automatically checked.'
            : 'Written from a fixed template using the results above.'}
        </p>
        <Markdown text={a.report.text} />
      </section>
      {a.notes.length > 0 && (
        <ul className="note">{a.notes.map((n) => <li key={n}>{n}</li>)}</ul>
      )}
      <p className="help">
        Model version {a.model_bundle_version} · guideline version {a.guideline_version}
      </p>
    </div>
  )
}
