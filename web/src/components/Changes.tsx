import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import type { ChangesResponse } from '../types'

/** What changed since the previous saved check (feature 2). Both records stay as stored. */
export default function Changes({ id }: { id: string }) {
  const [data, setData] = useState<ChangesResponse | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    api<ChangesResponse>(`/assessments/${encodeURIComponent(id)}/changes`, {
      signal: controller.signal,
    })
      .then((result) => { if (!controller.signal.aborted) setData(result) })
      .catch(() => { /* optional panel: stay quiet if it cannot load */ })
    return () => controller.abort()
  }, [id])

  if (!data?.previous) return null
  const moved = (data.diseases || []).filter((d) => d.sentences.length > 0)

  return (
    <section className="card changes-panel" aria-labelledby="changes-title">
      <h2 id="changes-title">What changed since your last check</h2>
      <p className="help">
        Compared with your check from{' '}
        <Link to={`/history/${data.previous.id}`}>
          {new Date(data.previous.created_at).toLocaleDateString()}
        </Link>
        {data.previous.overall_visit_text ? ` (${data.previous.overall_visit_text})` : ''}.
      </p>
      {data.version_note && <p className="note">{data.version_note}</p>}
      {data.inputs_changed && data.inputs_changed.length > 0 ? (
        <details>
          <summary>{data.inputs_changed.length} answers changed</summary>
          <ul>
            {data.inputs_changed.map((c) => (
              <li key={c.field}>{c.label}: {c.before} → {c.after}</li>
            ))}
          </ul>
        </details>
      ) : (
        <p>Your answers are the same as last time.</p>
      )}
      <div className="changes-grid">
        {moved.map((d) => (
          <article key={d.disease} className={d.band_changed ? 'band-changed' : ''}>
            <h3>{d.name}</h3>
            {d.sentences.map((s) => <p key={s}>{s}</p>)}
          </article>
        ))}
      </div>
    </section>
  )
}
