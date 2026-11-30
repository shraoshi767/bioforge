# Connect a real Firebase project

This guide is for a production deployment. Keep Firebase service-account keys outside this
repository, and never commit `.env` or `web/.env.local` files.

## 1. Create a Firebase project

Create a project in the Firebase console. Use its project ID wherever this guide says
`<PROJECT_ID>`.

## 2. Enable sign-in providers and authorized domains

In **Authentication → Sign-in method**, enable **Email/Password** and **Google**. In the
Authentication authorized domains settings, add the exact production site domain and `localhost`
for local development. Google sign-in has not yet been verified against a real Firebase project;
complete the checklist below before relying on it (`README.md`, “Using a real Firebase project”).

## 3. Create Firestore

Create a Firestore database in **production mode**. Do not enable direct client access: the
repository's Firestore rules deny all client reads and writes (`firebase/firestore.rules:1-6`).
The API accesses Firestore using server credentials.

## 4. Deploy Firestore rules and indexes

From the repository root, run:

```sh
cd firebase
npx firebase deploy --only firestore:rules,firestore:indexes --project <PROJECT_ID>
```

Confirm the deploy targets the intended project before approving it. The Firebase CLI uses the
rules and index files declared in `firebase/firebase.json` (`firebase/firebase.json:1-5`).

## 5. Configure the web app

In the Firebase console, register a web app in the project and copy its web-app settings. Create
`web/.env.local` from `web/.env.example`, then set:

```dotenv
VITE_USE_EMULATORS=false
VITE_API_URL=https://<your-api>
VITE_FIREBASE_API_KEY=<WEB_API_KEY>
VITE_FIREBASE_AUTH_DOMAIN=<AUTH_DOMAIN>
VITE_FIREBASE_PROJECT_ID=<PROJECT_ID>
VITE_FIREBASE_APP_ID=<WEB_APP_ID>
```

Use the real API's HTTPS origin for `VITE_API_URL`. These web settings identify the Firebase
project; the API key is not a service-account credential (`web/.env.example:1-7`). Do not put
server credentials in the web environment.

## 6. Configure the API environment

Set the API's production environment variables:

```dotenv
APP_ENV=production
AUTH_ENABLED=true
FIREBASE_PROJECT_ID=<PROJECT_ID>
FRONTEND_ORIGIN=https://<your-site>
DB_BACKEND=firestore
```

`FRONTEND_ORIGIN` must be one HTTPS origin, with no wildcard or path. Remove both
`FIREBASE_AUTH_EMULATOR_HOST` and `FIRESTORE_EMULATOR_HOST`; production startup rejects emulator
hosts, disabled auth, and the in-memory database (`src/api/settings.py:42-57`). Provide
`GOOGLE_APPLICATION_CREDENTIALS` pointing to a service-account key stored outside the repository,
or use the hosting platform's default credentials / secret manager. The project ID and credential
configuration must refer to the same Firebase project (`README.md`, “Using a real Firebase
project”).

## 7. Start the API and web app

Build the web app, then serve it and the API over HTTPS. The production API command documented by
the repository is:

```sh
uvicorn src.api.main:app_factory --factory --no-access-log --proxy-headers
```

Configure the hosting platform to provide the API environment above and route the HTTPS API URL
used by `VITE_API_URL` to this service (`README.md`, “Using a real Firebase project”).

## 8. First real sign-in checklist

- Open the production site and create an account with Email/Password.
- Follow the verification email and confirm the app recognizes the verified account.
- Accept the consent notice, complete a check, and confirm a saved result appears in History.
- Sign out, sign in again, and confirm only that account's history is visible.
- Use **Continue with Google** and verify that the Google account can sign in; this real-project
  flow has not yet been tested.
- Verify that password reset sends the expected email, and that deleting a record and deleting an
  account remove the corresponding data.

## 9. Troubleshooting

| Symptom | Checks |
|---|---|
| `auth/unauthorized-domain` | Add the exact production site domain in Firebase Authentication's authorized domains. For local testing, add `localhost` as well. |
| `auth/popup-blocked` | Allow popups for the site and retry Google sign-in. If it persists, use Email/Password while checking the browser's popup restrictions. |
| CORS error | Set `FRONTEND_ORIGIN` to the exact HTTPS site origin (scheme and host, with a port only when applicable); do not add a path, wildcard, or trailing route. Confirm `VITE_API_URL` points to the intended API. |
| 401 after sign-in | Confirm the web app and API use the same `FIREBASE_PROJECT_ID`, that the browser is signed in to that project, and that the API has valid server credentials. Confirm both emulator host variables are absent in production. |
| `consent_required` | Sign in and accept the current consent notice before starting an assessment. Consent is recorded by the authenticated API for its current consent version (`src/api/main.py:164-166,216-229`). |
| An unverified email cannot save | Open the verification link, return to the app, and use **I have verified it** to refresh the account state. Saving is disabled until the API sees a verified email; an assessment can still be run without saving (`web/src/App.tsx:19-41,92`; `src/api/main.py:268-285`). |
