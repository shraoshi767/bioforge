import { onAuthStateChanged, sendEmailVerification, signOut, type User } from 'firebase/auth'
import { MotionConfig } from 'framer-motion'
import { useCallback, useEffect, useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { api } from './api'
import FadingVideo from './components/FadingVideo'
import Navbar from './components/Navbar'
import { auth, usingEmulators } from './firebase'
import { SECOND_VIDEO } from './media'
import Assess from './pages/Assess'
import Consent from './pages/Consent'
import Home from './pages/Home'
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
  // Changes on every navigation, so choosing "New check" always starts a fresh form.
  const { key: visit, pathname, hash } = useLocation()
  // The server decides whether sign-in is used (AUTH_ENABLED). Assume yes until it answers.
  const authOn = form?.auth_enabled ?? true

  useEffect(() => onAuthStateChanged(auth, (next) => {
    setUser(next)
    setMe(null)
  }), [])

  const loadForm = useCallback(async () => {
    setError('')
    try {
      setForm(await api<FormConfig>('/form-config'))
    } catch (e) {
      setError((e as Error).message)
    }
  }, [])

  const loadMe = useCallback(async () => {
    setError('')
    try {
      setMe(await api<Me>('/me'))
    } catch (e) {
      setError((e as Error).message)
    }
  }, [])

  useEffect(() => { void loadForm() }, [loadForm])

  useEffect(() => {
    if (!hash) window.scrollTo(0, 0)
  }, [pathname, hash])

  useEffect(() => {
    if (authOn && form && user) void loadMe()
  }, [authOn, form, user, loadMe])

  // With sign-in off there is no account, consent step or email to verify.
  const canSave = !authOn || !!me?.email_verified
  const showHealthNav = !authOn || !user || !!me?.consented
  // The landing page is full width and has its own videos.
  const onHome = pathname === '/' && !error && !!form
    && (!authOn || user === null || (!!user && !!me?.consented))

  let page
  if (error) {
    page = (
      <div className="card" role="alert">
        <p>{error}</p>
        <button type="button" onClick={() => (form ? loadMe() : loadForm())}>Try again</button>
      </div>
    )
  } else if (!form || (authOn && user === undefined)) page = <p>Loading…</p>
  else if (authOn && !user) {
    page = (
      <Routes>
        <Route path="/" element={<Home form={form} />} />
        <Route path="/how-to-read" element={<HowToRead />} />
        <Route path="*" element={<SignIn />} />
      </Routes>
    )
  } else if (authOn && !me) page = <p>Loading…</p>
  else if (authOn && !me!.consented) {
    page = <Consent form={form} onAccepted={loadMe} />
  } else {
    page = (
      <>
        {!canSave && !onHome && <VerifyBanner onVerified={loadMe} />}
        <Routes>
          <Route path="/" element={<Home form={form} />} />
          <Route path="/check" element={<Assess key={visit} form={form} canSave={canSave} />} />
          <Route path="/history" element={<History showAccount={authOn} />} />
          <Route path="/history/:id" element={<Record />} />
          <Route path="/how-to-read" element={<HowToRead />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </>
    )
  }

  return (
    <MotionConfig reducedMotion="user">
      <a className="skip" href="#main">Skip to content</a>
      {!onHome && <FadingVideo src={SECOND_VIDEO} className="backdrop-video" />}
      <Navbar onHome={onHome} showHealthNav={showHealthNav}
        account={authOn && user && me?.consented && (
          <button type="button" className="secondary" onClick={() => signOut(auth)}>Sign out</button>
        )} />
      <main id="main" className={onHome ? 'main-home' : 'main-page'}>{page}</main>
      <footer>
        {form?.disclaimer ||
          'This tool estimates risk and suggests when to see a doctor. It is not a diagnosis and does not replace a doctor. Please discuss these results with a qualified healthcare professional.'}
      </footer>
    </MotionConfig>
  )
}
