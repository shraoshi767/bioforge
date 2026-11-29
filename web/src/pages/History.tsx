import { signOut } from 'firebase/auth'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import Trend from '../components/Trend'
import { auth } from '../firebase'
import type { Summary } from '../types'

const BAND = { low: 'Low', medium: 'Medium', high: 'High' }

export default function History({ showAccount }: { showAccount: boolean }) {
  const [items, setItems] = useState<Summary[]>([])
  const [cursor, setCursor] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [confirmText, setConfirmText] = useState('')

  const load = useCallback(async (after: string | null) => {
    setLoading(true)
    try {
      const query = after ? `&cursor=${encodeURIComponent(after)}` : ''
      const page = await api<{ items: Summary[]; next_cursor: string | null }>(
        `/assessments?limit=10${query}`,
      )
      setItems((current) => (after ? [...current, ...page.items] : page.items))
      setCursor(page.next_cursor)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load(null) }, [load])

  const remove = async (id: string) => {
    if (!window.confirm('Delete this record? This cannot be undone.')) return
    try {
      await api(`/assessments/${id}`, { method: 'DELETE' })
      setItems((current) => current.filter((r) => r.id !== id))
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const removeAccount = async () => {
    try {
      await api('/me', { method: 'DELETE' })
      await signOut(auth)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div>
      <h1>Your past checks</h1>
      {error && <p role="alert" className="error">{error}</p>}
      <Trend records={items} />
      {!loading && items.length === 0 && (
        <p>No saved checks yet. <Link to="/check">Start one</Link>.</p>
      )}
      {items.map((r) => (
        <article className="card" key={r.id}>
          <h2>{new Date(r.created_at).toLocaleString()}</h2>
          <p><span className={`chip level-${r.overall_visit_level}`}>{r.overall_visit_text}</span></p>
          {r.results.length > 0 && (
            <ul className="inline">
              {r.results.map((d) => (
                <li key={d.disease}>{d.name}: {d.band ? BAND[d.band] : 'no estimate'}</li>
              ))}
            </ul>
          )}
          <div className="row">
            <Link className="button" to={`/history/${r.id}`}>Open</Link>
            <button type="button" className="secondary" onClick={() => remove(r.id)}>Delete</button>
          </div>
        </article>
      ))}
      {loading && <p>Loading…</p>}
      {cursor && !loading && (
        <button type="button" className="secondary" onClick={() => load(cursor)}>Load older</button>
      )}
      {showAccount && <section className="card danger">
        <h2>Delete my account</h2>
        <p>This permanently removes every saved record and your sign-in account.</p>
        <label htmlFor="confirm">Type DELETE to confirm</label>
        <input id="confirm" value={confirmText} onChange={(e) => setConfirmText(e.target.value)} />
        <button type="button" disabled={confirmText !== 'DELETE'} onClick={removeAccount}>
          Delete my account and data
        </button>
      </section>}
    </div>
  )
}
