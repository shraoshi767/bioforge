import { useState } from 'react'
import { api } from '../api'
import type { FormConfig } from '../types'

export default function Consent({ form, onAccepted }: {
  form: FormConfig
  onAccepted: () => void
}) {
  const [agreed, setAgreed] = useState(false)
  const [error, setError] = useState('')

  const accept = async () => {
    try {
      await api('/me/consent', { method: 'POST', body: { version: form.consent_version } })
      onAccepted()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div className="card">
      <h1>Before you start</h1>
      <h2>What is stored</h2>
      <p>
        If you save a check, we keep your answers, the results, the advice, the report, the date,
        and your sign-in ID. We do not ask for your phone number, address or any government ID.
      </p>
      <h2>Why</h2>
      <p>So that you can look back at your earlier results and see how they change.</p>
      <h2>Who can see it</h2>
      <p>
        Only you, through this app. Your records are <strong>not</strong> used to train models and
        are not shared. The people who run this service control the database it is kept in.
      </p>
      <h2>Your control</h2>
      <ul>
        <li>You can run a check without saving it.</li>
        <li>You can delete any single record.</li>
        <li>You can delete your account and all your data.</li>
      </ul>
      <p className="note">
        This is a prototype. A legal and privacy review (for example under India&apos;s Digital
        Personal Data Protection Act, 2023) has not been completed.
      </p>
      <p><strong>{form.disclaimer}</strong></p>
      <label className="check">
        <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
        I have read this and I agree.
      </label>
      <button type="button" disabled={!agreed} onClick={accept}>Continue</button>
      {error && <p role="alert" className="error">{error}</p>}
    </div>
  )
}
