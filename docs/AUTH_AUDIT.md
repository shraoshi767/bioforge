# Authentication audit

Read-only review of the authentication-on and local authentication-off flows. No authentication
implementation was changed during this audit.

## 1. Where `AUTH_ENABLED` and `DisabledAuthService` change behavior

- `Settings.auth_enabled` defaults to `true`. `AUTH_ENABLED` is stripped and compared
  case-insensitively with `"false"`; outside `APP_ENV=local`, disabling auth and setting emulator
  hosts are rejected (`src/api/settings.py:18-49`).
- The example environment is local with `AUTH_ENABLED=false`; its comments describe the
  single-local-user mode and its local-only restriction (`.env.example:1-9`).
- The local launcher copies `.env.example` when `.env` is absent, requires `APP_ENV=local`, and
  branches on the exact lowercase string `false`: that branch selects in-memory storage, while
  the other branch starts Auth and Firestore emulators. Both branches start the API and web app
  (`scripts/run_local.sh:5-27`).
- `DisabledAuthService` returns the fixed, verified `local-dev` user without checking a token;
  `current_user` allows that service only for loopback requests (`src/api/auth.py:64-99`).
- The API selects `DisabledAuthService` when auth is off; its consent check then returns true,
  while `/form-config` exposes the auth flag to the frontend (`src/api/main.py:103-106,164-166,192-204`).
- Private API routes still use `Depends(current_user)`. Assessment saving is blocked for an
  unverified user unless the assessment is urgent; with disabled auth, the fixed user is already
  verified (`src/api/main.py:216-234,268-285,292-345`;
  `src/api/auth.py:72-91`).
- API tests cover private-route token failures, local auth-off behavior, and setting parsing,
  including mixed-case `"False"` (`tests/test_api.py:32-46,265-286`).

## 2. Frontend behavior with auth on and off

- The frontend reads the backend's `auth_enabled` flag and defaults to auth-on while that
  configuration is loading; in development without a Firebase API key it connects to the Auth
  emulator. Firebase auth uses session persistence (`web/src/App.tsx:55-56`;
  `web/src/firebase.ts:9-15,24-32`).
- With auth on, an unsigned user can access the landing and how-to-read pages but is sent to
  `SignIn` for other routes; signed-in users must load their profile and accept consent before
  using the health routes. With auth off, those sign-in and consent gates are skipped and the
  frontend considers saving allowed (`web/src/App.tsx:88-128`).
- The consent page requires the checkbox before posting the current consent version and
  continuing (`web/src/pages/Consent.tsx:9-15,23-51`).
- Email/password sign-in, account creation, email verification, password reset, and Google popup
  sign-in are implemented. The verification banner says results cannot be saved until the
  account is verified, and the assessment sends `save: save && canSave` (`web/src/pages/SignIn.tsx:4-8,47-60,80-89`;
  `web/src/App.tsx:19-41,92,121`;
  `web/src/pages/Assess.tsx:47,107,156-157`).
- History offers record opening/deletion and, when auth is on, account deletion; the app exposes
  sign-out after consent (`web/src/pages/History.tsx:40-90`;
  `web/src/App.tsx:137-141`).

## 3. Local launcher and emulator behavior

- `scripts/run_local.sh` requires a local environment, starts Ollama only when configured and
  available, selects in-memory storage without auth, and otherwise starts the Auth and Firestore
  emulators before starting the API and Vite (`scripts/run_local.sh:7-27`).
- The configured emulator endpoints are Auth on `127.0.0.1:9099` and Firestore on
  `127.0.0.1:8080`; the emulator UI is disabled (`firebase/firebase.json:6-10`).
- `scripts/test_emulator.sh` runs the whole pytest suite inside `firebase emulators:exec`, and
  the README documents the local app flow, verification link, and test commands
  (`scripts/test_emulator.sh:1-8`; `README.md:103-124`).

## 4. Gaps and fragile behavior

- Certain: the settings parser accepts mixed-case `"False"` as auth-off, but the shell launcher
  only recognizes lowercase `"false"`. With `AUTH_ENABLED=False`, the API disables auth while
  the launcher starts emulators instead of selecting memory storage
  (`src/api/settings.py:30-38`; `scripts/run_local.sh:17-22`;
  `tests/test_api.py:277-286`).
- Certain: the sign-in error map has messages for a few cases (including popup closed), but not
  explicit messages for popup-blocked or unauthorized-domain errors; unmapped errors use a
  generic message (`web/src/pages/SignIn.tsx:10-22,32-39`).
- Certain: the reviewed API and emulator tests exercise `TestClient` and emulator HTTP APIs,
  including token verification, email-verification state, Firestore CRUD/isolation, and account
  deletion; they do not exercise the React sign-in, consent, or popup screens
  (`tests/test_api.py:32-46,265-286`; `tests/test_emulator.py:25-31,93-155`).
- Suspected edge case: account creation occurs before sending the verification email. If that
  send fails, the UI shows the generic sign-in failure while the newly created account may
  already exist; there is no dedicated test for this sequence
  (`web/src/pages/SignIn.tsx:33-39,47-52`).

## 5. Manual end-to-end verification with Firebase emulators

1. In the untracked local `.env`, use `APP_ENV=local`, `AUTH_ENABLED=true`,
   `FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099`, and
   `FIRESTORE_EMULATOR_HOST=127.0.0.1:8080`; the example file documents these values and the
   launcher requires local mode (`.env.example:3-21`; `scripts/run_local.sh:7-11`).
2. Run `scripts/test_emulator.sh` and confirm the test suite passes; that script runs pytest with
   both emulators (`scripts/test_emulator.sh:1-8`).
3. Run `scripts/run_local.sh`, then open `http://localhost:5173/`; the launcher starts the
   emulators, API, and web app, and the README documents this URL
   (`scripts/run_local.sh:17-27`; `README.md:103-116`).
4. Create an email/password account, copy the verification link printed in the terminal into the
   browser, and select “I have verified it” (`web/src/pages/SignIn.tsx:47-52,65-89`;
   `README.md:114-117`; `web/src/App.tsx:19-41`).
5. Accept the consent checkbox and continue (`web/src/pages/Consent.tsx:9-15,48-51`).
6. Save two assessments, confirm both appear in History, and open one (`web/src/pages/Assess.tsx:47,107,156-157`;
   `web/src/App.tsx:121-128`; `web/src/pages/History.tsx:55-76`).
7. Delete one assessment, sign out, sign back in to the same account, and confirm the other
   assessment remains (`web/src/pages/History.tsx:40-62`;
   `web/src/App.tsx:137-141`; `tests/test_emulator.py:109-128`).
8. Delete the account by typing `DELETE`; verify account and data deletion (`web/src/pages/History.tsx:46-50,83-90`;
   `tests/test_emulator.py:140-153`).
