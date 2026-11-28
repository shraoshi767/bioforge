import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import Result from '../components/Result'
import type { Assessment } from '../types'

export default function Record() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [record, setRecord] = useState<Assessment | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<Assessment>(`/assessments/${encodeURIComponent(id!)}`)
      .then(setRecord)
      .catch((e: Error) => setError(e.message))
  }, [id])

  const remove = async () => {
    if (!window.confirm('Delete this record? This cannot be undone.')) return
    try {
      await api(`/assessments/${encodeURIComponent(id!)}`, { method: 'DELETE' })
      navigate('/history')
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div>
      <p><Link to="/history">← Back to history</Link></p>
      {error && <p role="alert" className="error">{error}</p>}
      {record && (
        <>
          <p>
            Saved on {new Date(record.created_at).toLocaleString()}. This is a snapshot: it is
            never recalculated with newer models.
          </p>
          <Result assessment={record} />
          <button type="button" className="secondary" onClick={remove}>Delete this record</button>
        </>
      )}
      {!record && !error && <p>Loading…</p>}
    </div>
  )
}
