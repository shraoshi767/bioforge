# bioforge, hi lol

# Disease Risk and Doctor-Visit Advisor

An adult fills in a short form and sees an estimated risk band for **hypertension, diabetes,
stroke, obesity and chronic kidney disease**, the factors behind each band, rule-based advice on
whether and how soon to see a doctor, and a history of past checks.

**Decision support only. Not a diagnosis. A prototype, not cleared for real patients.**

Each condition is shown with a band and a percentage. The percentage is relative to that
condition's dataset; it is not a person's real-world chance.

## Honest limitations

- Most datasets are cross-sectional. The models estimate a **risk profile** resembling people who
  have a condition. They do not forecast the future and do not diagnose.
- **None of the models is validated on the general Indian population.** Hypertension, diabetes and
  obesity use a 2015 US survey, stroke the 2023 US survey and kidney disease the US NHANES
  survey (2011-2018), where kidney disease is defined from measured blood and urine tests. These
  carry visible caveats in the app. When height and weight are given, obesity is judged from the
  measured BMI, not from a model.
- When a defining value (for example blood pressure for hypertension) is left out of a model to
  avoid leakage, the **rule layer** reacts to that value directly.
- Small datasets give wide confidence intervals and lower trust.
- Guideline thresholds and citations are only as reliable as their verification status. **All are
  currently unverified.**
- This tool does not replace clinical judgement or emergency care.

See [docs/MODEL_CARD.md](docs/MODEL_CARD.md) for the numbers and
[docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) for what still needs a decision.

## Requirements

Python 3.11, Node 20+, Java 21+ (Firebase emulators), and on macOS `brew install libomp`.
For model-written reports: [Ollama](https://ollama.com) and about 10 GB of disk.

## Setup

```sh
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt
(cd web && npm ci)
(cd firebase && npm ci)
cp .env.example .env
ollama pull gemma4:e4b      # optional; run `ollama serve` first. Without it the template is used
```

## Where to put datasets

Raw files are not in git and are never modified.

| Folder | File |
|---|---|
| `data/raw/hypertension/`, `data/raw/diabetes/`, `data/raw/obesity/` | `diabetes_012_health_indicators_BRFSS2015.csv` (Kaggle BRFSS 2015 health indicators) |
| `data/raw/stroke/` | `LLCP2023.XPT` (training and test) and `LLCP2025.XPT` (later-year check), from CDC BRFSS |
| `data/raw/ckd/nhanes_2011_2018/{G,H,I,J}/` and `data/raw/ckd/nhanes_2021_2023/L/` | CDC NHANES public files (training and test; later-cycle check), see below |

The stroke files come from the CDC's annual data pages for
[2023](https://www.cdc.gov/brfss/annual_data/annual_2023.html) and
[2025](https://www.cdc.gov/brfss/annual_data/annual_2025.html): download the "SAS Transport
Format" zip for each, unzip it, remove the space at the end of the file name and move the file
into `data/raw/stroke/`. Together they take about 2 GB.

```sh
cd data/raw/stroke
curl -fO https://www.cdc.gov/brfss/annual_data/2023/files/LLCP2023XPT.zip
curl -fO https://www.cdc.gov/brfss/annual_data/2025/files/LLCP2025XPT.zip
unzip LLCP2023XPT.zip && mv "LLCP2023.XPT " LLCP2023.XPT
unzip LLCP2025XPT.zip && mv "LLCP2025.XPT " LLCP2025.XPT
rm LLCP2023XPT.zip LLCP2025XPT.zip
```

The kidney files are the NHANES public-use SAS transport files for each cycle, about 130 MB in
all. Each cycle folder holds DEMO, BIOPRO, ALB_CR, BMX, BPQ, DIQ, MCQ, SMQ, KIQ_U, HSQ and PAQ:

```sh
cd data/raw/ckd
for pair in "2011 G" "2013 H" "2015 I" "2017 J" "2021 L"; do
  set -- $pair
  case $2 in L) dir=nhanes_2021_2023/L ;; *) dir=nhanes_2011_2018/$2 ;; esac
  mkdir -p "$dir"
  for f in DEMO BIOPRO ALB_CR BMX BPQ DIQ MCQ SMQ KIQ_U HSQ PAQ; do
    curl -fsSo "$dir/${f}_$2.xpt" "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/$1/DataFiles/${f}_$2.xpt"
  done
done
```

The earlier UCI (India) and BD-KDD (Bangladesh) kidney files are no longer used (D14).
The earlier Kaggle stroke file is no longer used (see `docs/DECISIONS.md`, D11).
`BD-KDD Dataset.csv` and `chronic_kidney_disease.arff` (in `ckd/`) and `ObesityDataSet_raw_and_data_sinthetic.csv` (in `obesity/`)
are audited but not used. Remove them if you do not have them. A new file must be registered in
`scripts/audit_data.py` (`FILES`) and, to be used, in `config/labels.yaml` with a loader.

## Pipeline

Run from the project folder, in this order:

```sh
.venv/bin/python scripts/audit_data.py          # docs/DATA_AUDIT.md
.venv/bin/python scripts/build_dataset.py       # 80:20 split, locks the test sets
.venv/bin/python scripts/derive_form.py         # form fields, from training data only
.venv/bin/python scripts/train.py --disease all # model bundle in artifacts/
.venv/bin/python scripts/evaluate.py            # ONE final test-set evaluation
.venv/bin/python scripts/make_model_card.py
.venv/bin/python scripts/build_peer_reference.py # peer percentiles (training rows only)
```

The repository already contains the first run's reports, so reproducing the pipeline creates a
new bundle and needs `evaluate.py --force "reproduction"` before `make_model_card.py`. The files
`shap_background.parquet` (sample dataset rows) are written locally by training and not committed.

To replace or retrain one model, add `--disease stroke` (or another) to `build_dataset.py`,
`train.py` and `evaluate.py`; the other models are copied unchanged into the new bundle.
`evaluate.py --compare-bundle VERSION` also scores an older model on the same new test rows.

`derive_form.py` and `train.py` take a while on the large surveys. `evaluate.py` refuses to
run a second time; `--force "reason"` exists for documented reasons, never for tuning, and is
logged in `reports/evaluation_log.jsonl`.

## Run the app locally

```sh
scripts/run_local.sh
```

**Sign-in is currently switched off** (`AUTH_ENABLED=false` in `.env`): the app opens straight on
the form, history is kept in memory and no emulators start. This works only with `APP_ENV=local`,
from this computer. Set `AUTH_ENABLED=true` to bring back login, consent and email verification;
the rest of this section then applies.

Open <http://localhost:5173>. This uses the Firebase **emulators** with the demo project, so data
disappears when you stop. After signing up with email, copy the verification link printed in the
terminal into your browser, then press "I have verified it". The Google button opens the
emulator's pretend account chooser.

## Deploying on Vercel

The root `vercel.json` configures two services in one Vercel project: `web` serves the Vite app at
`/`, and `app` serves the FastAPI API at `/api/*`. The browser calls the API through that public
same-origin route; the static frontend cannot use runtime-only service bindings. No internal
service bindings are needed unless a server-side service-to-service call is added later.

In Vercel, configure the Firebase web settings (`VITE_FIREBASE_API_KEY`,
`VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, and `VITE_FIREBASE_APP_ID`) for the `web`
service build, and set `VITE_USE_EMULATORS=false`. For the `app` service, set
`FIREBASE_PROJECT_ID` and add a sensitive `FIREBASE_SERVICE_ACCOUNT_JSON` runtime variable
containing the Firebase service-account JSON.
Grant that account the Firebase Auth and Firestore permissions the app needs. The API derives its
HTTPS CORS origin from Vercel's `VERCEL_URL` unless `FRONTEND_ORIGIN` is explicitly set.
`APP_ENV` defaults to `production`; `GEMMA_BACKEND` defaults to `none` on Vercel, so reports use
the built-in template unless an external report writer is configured.

For local Vercel routing and service integration, install the Vercel CLI and run `vercel dev` from
the repository root. Deployment still requires a Firebase project and valid service credentials.

## Tests

```sh
.venv/bin/python -m pytest          # emulator tests are skipped
scripts/test_emulator.sh            # everything, with the Firebase emulators
.venv/bin/ruff check .
(cd web && npm run build)
```

Model tests need a trained bundle.

## Using a real Firebase project

1. Create a project, enable **Authentication** (Email/Password and Google) and **Firestore**.
2. Deploy the deny-all rules: `cd firebase && npx firebase deploy --only firestore:rules --project <id>`.
3. API environment: `APP_ENV=production`, `FIREBASE_PROJECT_ID=<id>`,
   `FRONTEND_ORIGIN=https://<your-site>`, and `GOOGLE_APPLICATION_CREDENTIALS` pointing to a key
   kept **outside** the repository (or use the platform's secret manager / default credentials).
   Remove both `*_EMULATOR_HOST` variables; the API refuses to start with them outside local mode.
4. Web: put the project's web settings in `web/.env.local` with `VITE_USE_EMULATORS=false` and
   `VITE_API_URL=https://<your-api>`, then `npm run build`.
5. Serve both over HTTPS. Start the API with
   `uvicorn src.api.main:app_factory --factory --no-access-log --proxy-headers`.

Read [docs/PRIVACY.md](docs/PRIVACY.md) first.

## Environment variables

| Name | Meaning | Default if unset |
|---|---|---|
| `APP_ENV` | `local` allows http and emulators | `production` |
| `FRONTEND_ORIGIN` | the one allowed browser origin | `http://localhost:5173` |
| `AUTH_ENABLED` | `false` switches sign-in off (local only) | `true` |
| `FIREBASE_PROJECT_ID` | Firebase project | `demo-risk-advisor` |
| `GOOGLE_APPLICATION_CREDENTIALS` | service account key path | platform default |
| `FIREBASE_AUTH_EMULATOR_HOST`, `FIRESTORE_EMULATOR_HOST` | local only | unset |
| `DB_BACKEND` | `firestore` or `memory` (local only) | `firestore` |
| `GEMMA_BACKEND` | `ollama`, `transformers`, `none` | `ollama` |
| `GEMMA_MODEL`, `OLLAMA_URL`, `GEMMA_TIMEOUT_SECONDS` | Ollama settings | `gemma4:e4b`, local, 180 |
| `GEMMA_TRANSFORMERS_MODEL` | for the transformers backend (also install `torch`, `transformers`) | `google/gemma-4-E4B-it` |
| `ASSESS_RATE_PER_MINUTE` | per-user limit | 20 |

## Verifying guidelines

All clinical constants are in `config/guidelines.yaml`. For each entry a qualified reviewer should:

1. open the cited source and find the exact section;
2. confirm the threshold in `condition`, the urgency in `level` and the wording in `advice`;
3. replace "Section: to be verified" in the citation with the real section;
4. add `verified: true` to **that entry** (do not flip the shared `sources:` block unless every
   rule using it has been checked), and bump `version`.

Then run the tests and `make_model_card.py`. The "unverified guideline" badge disappears only for
verified entries.

## Layout

`config/` all rules and settings · `src/data` loading and splits · `src/models` pipelines, blend,
calibration, fallback · `src/rules` doctor-visit engine · `src/explain` reasons · `src/report`
report data, Gemma, checker, template · `src/db` storage · `src/api` FastAPI · `web/` React app ·
`firebase/` rules and emulators · `scripts/` · `docs/` · `tests/`.

The specification is [PROJECT_SPEC.md](PROJECT_SPEC.md).
