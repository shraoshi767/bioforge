import { onAuthStateChanged, sendEmailVerification, signOut, type User } from 'firebase/auth'
import { useCallback, useEffect, useState } from 'react'
import { Link, NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { api } from './api'
import { auth, usingEmulators } from './firebase'
import Assess from './pages/Assess'
import Consent from './pages/Consent'
import History from './pages/History'
import HowToRead from './pages/HowToRead'
import Record from './pages/Record'
import SignIn from './pages/SignIn'
import type { FormConfig, Me } from './types'

function VerifyBanner({ onVerified }: { onVerified: () => void }) {
  const [message, setMessage] = useState('')
  const resend = async () => {
    try {
      await sendEmailVerification(auth.currentUser!)
      setMessage('Verification email sent.')
    } catch {
      setMessage('Could not send the email just now. Try again in a minute.')
    }
  }
  const check = async () => {
    await auth.currentUser!.reload()
    await auth.currentUser!.getIdToken(true)
    if (auth.currentUser!.emailVerified) onVerified()
    else setMessage('Your email is not verified yet.')
  }
  return (
    <div className="banner" role="status">
      <strong>Verify your email to save results.</strong> You can still run a check without saving.
      {usingEmulators && ' (Local mode: the verification link is printed in the emulator terminal.)'}
      <div className="row">
        <button type="button" className="secondary" onClick={resend}>Send the email again</button>
        <button type="button" className="secondary" onClick={check}>I have verified it</button>
      </div>
      {message && <p>{message}</p>}
    </div>
  )
}

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined)
  const [me, setMe] = useState<Me | null>(null)
  const [form, setForm] = useState<FormConfig | null>(null)
  const [error, setError] = useState('')

  useEffect(() => onAuthStateChanged(auth, (next) => {
    setUser(next)
    setMe(null)
  }), [])

  const load = useCallback(async () => {
    setError('')
    try {
      const [meData, formData] = await Promise.all([
        api<Me>('/me'),
        api<FormConfig>('/form-config'),
      ])
      setMe(meData)
      setForm(formData)
    } catch (e) {
      setError((e as Error).message)
    }
  }, [])

  useEffect(() => {
    if (user) void load()
  }, [user, load])

  let page
  if (user === undefined) page = <p>Loading…</p>
  else if (!user) {
    page = (
      <Routes>
        <Route path="/how-to-read" element={<HowToRead />} />
        <Route path="*" element={<SignIn />} />
      </Routes>
    )
  } else if (error) {
    page = (
      <div className="card" role="alert">
        <p>{error}</p>
        <button type="button" onClick={load}>Try again</button>
      </div>
    )
  } else if (!me || !form) page = <p>Loading…</p>
  else if (!me.consented) {
    page = <Consent form={form} onAccepted={load} />
  } else {
    page = (
      <>
        {!me.email_verified && <VerifyBanner onVerified={load} />}
        <Routes>
          <Route path="/" element={<Assess form={form} canSave={me.email_verified} />} />
          <Route path="/history" element={<History />} />
          <Route path="/history/:id" element={<Record />} />
          <Route path="/how-to-read" element={<HowToRead />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </>
    )
  }

  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header>
        <Link to="/" className="brand">Health Risk Advisor</Link>
        <nav aria-label="Main">
          {user && me?.consented && (
            <>
              <NavLink to="/" end>New check</NavLink>
              <NavLink to="/history">History</NavLink>
            </>
          )}
          <NavLink to="/how-to-read">How to read this</NavLink>
          {user && (
            <button type="button" className="link" onClick={() => signOut(auth)}>Sign out</button>
          )}
        </nav>
      </header>
      <main id="main">{page}</main>
      <footer>
        {form?.disclaimer ||
          'This tool estimates risk and suggests when to see a doctor. It is not a diagnosis and does not replace a doctor. Please discuss these results with a qualified healthcare professional.'}
      </footer>
    </>
  )
}
