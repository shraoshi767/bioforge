import {
  createUserWithEmailAndPassword,
  GoogleAuthProvider,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
} from 'firebase/auth'
import { useState, type FormEvent } from 'react'
import { auth } from '../firebase'

const MESSAGES: Record<string, string> = {
  'auth/invalid-credential': 'The email or password is not correct.',
  'auth/wrong-password': 'The email or password is not correct.',
  'auth/user-not-found': 'The email or password is not correct.',
  'auth/email-already-in-use': 'An account with this email already exists. Sign in instead.',
  'auth/weak-password': 'Choose a password of at least 8 characters.',
  'auth/invalid-email': 'Enter a valid email address.',
  'auth/popup-closed-by-user': 'The Google sign-in window was closed.',
  'auth/too-many-requests': 'Too many attempts. Please wait and try again.',
  'auth/network-request-failed': 'Cannot reach the sign-in service.',
}

export default function SignIn() {
  const [mode, setMode] = useState<'in' | 'up'>('in')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true)
    setMessage('')
    try {
      await action()
    } catch (e) {
      const code = (e as { code?: string }).code || ''
      setMessage(MESSAGES[code] || 'Sign-in did not work. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      if (mode === 'in') await signInWithEmailAndPassword(auth, email, password)
      else {
        if (password.length < 8) throw Object.assign(new Error(), { code: 'auth/weak-password' })
        const created = await createUserWithEmailAndPassword(auth, email, password)
        await sendEmailVerification(created.user)
      }
    })
  }

  const reset = () =>
    run(async () => {
      if (!email) throw Object.assign(new Error(), { code: 'auth/invalid-email' })
      await sendPasswordResetEmail(auth, email)
      setMessage('If that account exists, a reset email has been sent.')
    })

  return (
    <div className="card narrow">
      <h1>{mode === 'in' ? 'Sign in' : 'Create an account'}</h1>
      <p>Check your estimated risk for five common conditions and when to see a doctor.</p>
      <form onSubmit={submit}>
        <label htmlFor="email">Email</label>
        <input id="email" type="email" autoComplete="email" required value={email}
          onChange={(e) => setEmail(e.target.value)} />
        <label htmlFor="password">Password</label>
        <input id="password" type="password" required value={password}
          autoComplete={mode === 'in' ? 'current-password' : 'new-password'}
          onChange={(e) => setPassword(e.target.value)} />
        <button type="submit" disabled={busy}>
          {mode === 'in' ? 'Sign in' : 'Create account'}
        </button>
      </form>
      <button type="button" className="secondary wide" disabled={busy}
        onClick={() => run(() => signInWithPopup(auth, new GoogleAuthProvider()))}>
        Continue with Google
      </button>
      {message && <p role="alert" className="error">{message}</p>}
      <p className="row">
        <button type="button" className="link" onClick={() => setMode(mode === 'in' ? 'up' : 'in')}>
          {mode === 'in' ? 'New here? Create an account' : 'Have an account? Sign in'}
        </button>
        {mode === 'in' && (
          <button type="button" className="link" onClick={reset}>Forgot password?</button>
        )}
      </p>
    </div>
  )
}
