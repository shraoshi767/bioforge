import { initializeApp } from 'firebase/app'
import {
  browserSessionPersistence,
  connectAuthEmulator,
  initializeAuth,
  browserPopupRedirectResolver,
} from 'firebase/auth'

const env = import.meta.env
const useEmulators =
  env.VITE_USE_EMULATORS === 'true' || (env.DEV && !env.VITE_FIREBASE_API_KEY)

if (!useEmulators && !env.VITE_FIREBASE_API_KEY) {
  throw new Error('Firebase is not configured. Copy web/.env.example to web/.env.local.')
}

const app = initializeApp({
  apiKey: env.VITE_FIREBASE_API_KEY || 'demo-api-key',
  authDomain: env.VITE_FIREBASE_AUTH_DOMAIN || 'demo-risk-advisor.firebaseapp.com',
  projectId: env.VITE_FIREBASE_PROJECT_ID || 'demo-risk-advisor',
  appId: env.VITE_FIREBASE_APP_ID || 'demo-app-id',
})

// Session persistence: closing the tab signs the person out, which suits health data.
export const auth = initializeAuth(app, {
  persistence: browserSessionPersistence,
  popupRedirectResolver: browserPopupRedirectResolver,
})

if (useEmulators) {
  connectAuthEmulator(auth, 'http://127.0.0.1:9099', { disableWarnings: true })
}

export const usingEmulators = useEmulators
