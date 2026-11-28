# Disease Risk and Doctor-Visit Advisor: Build and Training Specification

> This file is the single source of truth for Claude Code. Read all of it before writing code.
> Follow the order in **Section 21 (Build order)** and pass every check in **Section 22**.
> Where this spec says "verify", do not guess. Record the item in `docs/OPEN_QUESTIONS.md` and continue with a clearly marked placeholder.

---

## 1. Purpose

A patient logs in, fills in a short form, and sees:

1. an **estimated risk band (low / medium / high) for each of five diseases**, shown individually,
2. the **reasons** behind each band, written in plain language by Gemma 4 E4B from structured data,
3. a clear **"should I visit a doctor, and how soon" recommendation**,
4. a **history of their past assessments**, stored against their account.

The five diseases:

1. Hypertension
2. Diabetes
3. Stroke
4. Obesity
5. Chronic kidney disease (CKD)

**This tool is decision support. It is not a diagnosis.** It estimates risk and advises whether to see a doctor. Never write "you have", "you are diagnosed with" or "you will develop". Use wording such as "your profile shows a higher estimated risk of ..., based on patterns in the data".

---

## 2. Decisions already made (do not revisit)

| Topic | Decision |
|---|---|
| Diseases | Hypertension, diabetes, stroke, obesity, CKD. **Nothing else.** (Anemia, dyslipidemia and cancer reminders are no longer in scope.) |
| Data | **Five individual datasets, one per disease**, supplied by the user in `data/raw/<disease>/` |
| Input | Web form. **The exact fields are decided after auditing the datasets** (Section 6). No OCR. |
| Models | **Logistic regression + LightGBM**, blended with a per-disease weight, with single-model fallback |
| Report | **Gemma 4 E4B** (`google/gemma-4-E4B-it`) writes the reasons. Wording only. It decides nothing. |
| Split | **80:20 train/test**, stratified, group-aware, fixed seed (Section 8) |
| Login | **Firebase Authentication** |
| Storage | Backend database holding each patient's assessments so they can view past records (Section 15) |
| Guidelines | Indian sources only: ICMR, NP-NCD, Indian Guidelines on Hypertension, RSSDI, and Indian obesity consensus guidance. Verify every citation. |
| Output | Risk band per disease, reasons, doctor-visit advice, guideline cited |
| **Removed** | **Cost and price lookup is removed. Do not build it.** Also out of scope: OCR, gamification, multilingual content, payments, doctor booking |

---

## 3. Hard rules

1. Never diagnose. Never output a diagnosis label.
2. The language model never chooses risk, thresholds, doctor-visit urgency, guideline claims or numbers. It only phrases structured data.
3. Do not invent clinical thresholds or citations. Every clinical constant lives in `config/guidelines.yaml` with a source and a `verified` flag.
4. Do not silently use synthetic data. If a dataset looks synthetic or oversampled, flag it and follow Section 7.4.
5. Do not touch the test set (the 20 percent holdout) until final evaluation.
6. Patient health data is sensitive. Section 15 sets the security rules. They are mandatory.
7. Never claim a model is validated on Indian patients unless it was evaluated on Indian data. Say so honestly in the model card and in the app.
8. Do not add features not listed here without recording them in `docs/DECISIONS.md`.
9. Never commit secrets. Firebase service account keys, API keys and `.env` files stay out of git.

---

## 4. Tech stack

**Backend and ML**
- Python 3.11
- `pandas`, `numpy`, `scikit-learn`, `lightgbm`, `shap`, `scipy`, `optuna`
- `pydantic`, `pyyaml`
- `fastapi`, `uvicorn`, `firebase-admin`
- `joblib`, `matplotlib`
- `transformers` + `torch`, or an Ollama client, for Gemma 4 E4B
- `pytest`, `httpx`, `ruff`

**Frontend**
- React + Vite + TypeScript
- Firebase Web SDK (Authentication)
- A small component library or plain CSS. Keep it simple and accessible.

**Infrastructure**
- Firebase Authentication
- Firestore (default database choice, Section 15). Keep access behind a repository interface so it can be swapped for Postgres later.
- Firebase Emulator Suite for local development and tests

Pin **exact versions** in `requirements.txt` and `package.json`. Store library versions in the model bundle metadata and check them at load time. Use `random_state=42` everywhere via one `seed_everything()` helper.

---

## 5. Repository layout

```
risk-advisor/
├── PROJECT_SPEC.md
├── README.md
├── requirements.txt
├── .env.example
├── config/
│   ├── features.yaml            # canonical feature definitions (generated and reviewed, Section 6)
│   ├── form_fields.yaml         # the final form, derived from the data
│   ├── labels.yaml              # label definitions per disease
│   ├── guidelines.yaml          # rules, thresholds, citations, verified flags
│   ├── training.yaml            # split, CV, seeds, search spaces
│   └── bands.yaml               # risk band thresholds (written by training)
├── data/
│   ├── raw/<disease>/           # supplied datasets, never modified
│   ├── interim/
│   └── processed/<disease>/     # train.parquet, test.parquet, split_ids.json
├── docs/
│   ├── DATA_AUDIT.md
│   ├── INPUT_DECISION.md        # why each form field exists
│   ├── DATA_DICTIONARY.md
│   ├── MODEL_CARD.md
│   ├── PRIVACY.md
│   ├── OPEN_QUESTIONS.md
│   └── DECISIONS.md
├── src/
│   ├── data/                    # loaders, harmonizers, label builders, splitters
│   ├── models/                  # LR, LightGBM, blend, calibration, fallback
│   ├── explain/                 # coefficients and SHAP factors
│   ├── rules/                   # doctor-visit engine, red flags, suggested checks
│   ├── report/                  # structured report data, Gemma client, checker, template
│   ├── api/                     # FastAPI app, auth dependency
│   └── db/                      # repository interface, Firestore implementation, in-memory test version
├── web/                         # React frontend
├── firebase/
│   ├── firestore.rules
│   ├── firebase.json
│   └── emulator config
├── scripts/                     # audit_data.py, derive_form.py, build_dataset.py, train.py, evaluate.py, make_model_card.py
├── artifacts/                   # versioned model bundles
├── reports/                     # metrics, plots
└── tests/
```

---

## 6. Deciding the form inputs from the data

**Do not hard-code the form.** Derive it from the five datasets. This is the first design task after the audit.

### 6.1 Candidate pool

These are the kinds of fields that may exist. Use only what the datasets actually contain.

| Group | Candidates |
|---|---|
| Basics | age, sex |
| Body measures | height, weight, BMI, waist circumference |
| Vitals | systolic BP, diastolic BP, heart rate |
| Lifestyle | smoking, alcohol, physical activity, diet and eating habits, sleep, screen time |
| History | known hypertension, known diabetes, known heart disease, previous stroke or mini-stroke, family history |
| Labs | fasting or random glucose, HbA1c, serum creatinine, urea, eGFR, urine albumin or dipstick, cholesterol, hemoglobin, sodium, potassium |
| Context | residence type, work type, marital status, treatment status |

### 6.2 Procedure (`scripts/derive_form.py`)

For each disease, using the **training portion only**:

1. List features available in that dataset after harmonization (Section 7).
2. Drop features with more than **40 percent missing**, or with no plausible way for a patient to supply them.
3. Drop **label-defining features** for that disease (Section 9.2). They are handled by the rule layer.
4. Rank the rest with permutation importance and a leave-one-feature-group-out ablation (change in OOF AUROC and Brier score, in CV).
5. Keep a feature in the model if it improves OOF Brier or AUROC beyond noise (paired bootstrap), **or** it is needed for safety rules.
6. Mark each retained feature `required` (missing rate under 10 percent in training and easy for a patient to know) or `optional`.
7. **Socio-demographic proxies** such as marital status, work type and residence type are excluded unless ablation shows a clear gain. Record the reasoning. Do not use them just because they exist.
8. Build one **combined form**: the union of the five diseases' retained fields, grouped into sections. Each field records which diseases use it.
9. Write the result to `config/form_fields.yaml` and `docs/INPUT_DECISION.md` (a table: field, unit, which diseases, required or optional, importance, reason).

### 6.3 Form requirements

- Aim for **about 25 fields or fewer** in total. If the union is larger, rank by importance across diseases and cut the least useful, recording the decision.
- Each field has: plain-language label, unit, allowed range, a short help text, and an "I don't know" option where sensible.
- Support unit switching for glucose and creatinine (mg/dL and mmol/L, µmol/L), converted internally.
- A disease's model runs only if its **required** fields are present. Otherwise that disease shows "Not enough information" and states which fields would let it run. Never impute a required field silently.
- Optional fields missing at inference are handled by the model's missing-value logic (Section 10.1).
- **Acute symptoms screen first** (Section 11.2). It is not used for training.

### 6.4 Unit and range handling

Write `config/features.yaml` with, for every retained feature: canonical name, type, unit, plausible range, categories. Implement and test a unit converter (glucose mmol/L x 18.016, creatinine µmol/L divided by 88.4, cholesterol mmol/L x 38.67, height and weight conversions). If a dataset's unit is unclear, **stop and flag it**. Do not assume. If creatinine is present and eGFR is not, compute eGFR with the CKD-EPI 2021 race-free equation, unit-tested against published examples. Impossible values become NaN in training data (counted in the audit, never silently clipped). The form validator rejects out-of-range values with a clear message.

---

## 7. Data audit

### 7.1 Layout

Datasets live in `data/raw/<disease>/` where `<disease>` is one of `hypertension`, `diabetes`, `stroke`, `obesity`, `ckd`. A folder may contain several files. Never modify raw files.

### 7.2 `scripts/audit_data.py` (run first)

For every file, write to `docs/DATA_AUDIT.md`:

- path, format, rows, columns, file hash
- column mapping to canonical names, with the original unit and any conversion
- missingness per feature
- age range, sex split, country or population, year, source
- label column, how it is defined, count of positives and negatives, prevalence
- duplicates, impossible values
- **suspicion flags**: looks synthetic or oversampled (for example a class balance far from real prevalence, many non-integer values in fields that should be whole numbers, duplicated near-identical rows), wrong population, unclear units, unclear label, too small
- recommended role (Section 7.3) and a reason

Also print the first lines of the file, the dtype table and a short human-readable summary so the user can check Claude Code read the data correctly.

### 7.3 Roles

| Condition | Role |
|---|---|
| 1,000 or more positive cases, real measured data | `train_test` |
| 200 to 999 positives | `train_test`, but heavily regularized LightGBM (or LR only), flag as `moderate_confidence` |
| Under 200 positives | `train_test` with **LR only**, repeated stratified CV, flag as `low_confidence`, report wide confidence intervals. (Each disease has only one dataset, so there is no other source.) |
| Unclear label or units that cannot be resolved | `blocked` until the user answers |
| Looks synthetic or heavily oversampled | Section 7.4 |

### 7.4 Synthetic or oversampled data

Some public obesity, stroke and diabetes datasets are partly synthetic or heavily balanced. If the audit flags this:

1. Stop and add a question to `docs/OPEN_QUESTIONS.md` with the evidence.
2. If the user does not answer, proceed with the dataset but set `prototype_only: true` in that disease's bundle, put a visible "prototype-grade estimate" notice in the app for that disease, and state it in the model card.
3. Evaluate prevalence-dependent metrics with the **real-world prevalence** noted where known (for calibration and bands), and say that the dataset's class balance is not realistic.

### 7.5 Populations

Record whether each dataset is Indian, South Asian or other. If a dataset is not Indian, set `population_caveat: true` for that disease and show a notice in the report and model card.

### 7.6 `source_dataset` is never a model feature.

---

## 8. Train/test split (80:20) and validation protocol

Follow exactly. Apply per disease.

### 8.1 Primary split

After harmonization, cleaning and label construction:

1. Split **80 percent train, 20 percent test**.
2. **Stratify on the label** (also on sex when the sample allows, via a combined stratum key).
3. If the data has groups (household, cluster, patient ID with repeated rows), use a **group-aware split** so no group is in both sides.
4. `random_state=42`. Save row IDs in `data/processed/<disease>/split_ids.json`. Rerunning must give the identical split. Test this.
5. Write `train.parquet` and `test.parquet`. Log row counts and positive rates.
6. **The test set is locked.** No tuning, imputer or scaler fitting, feature selection, blend weight, calibration or threshold choice may use it. This includes the form-derivation procedure in Section 6.2 (training portion only).

### 8.2 Validation inside the 80 percent train set

- **5-fold stratified (group-aware where relevant) cross-validation** on the train set only. For `low_confidence` datasets use **5x repeated** CV.
- Tuning happens inside this CV.
- **Out-of-fold (OOF) predictions** from LR and LightGBM are used to choose the blend weight, fit the calibrators and choose band thresholds.
- Then refit the final LR and LightGBM on the full 80 percent and apply the OOF-derived weight, calibrators and thresholds.
- All preprocessing is inside a `Pipeline`, fitted within each fold.

### 8.3 Final evaluation

- Evaluate **once** on the 20 percent test set. Save `reports/<disease>/test_metrics.json`.
- Do not retune after seeing test results. If results are weak, say so in the model card.

### 8.4 Reporting (per disease, for LR, LightGBM and blend)

AUROC, AUPRC, Brier score, log loss, ECE with a calibration plot, sensitivity, specificity, PPV and NPV at each band threshold, 95 percent bootstrap confidence intervals (1,000 resamples), and performance by sex and age band where sample size allows.

---

## 9. Labels and leakage

### 9.1 Labels (`config/labels.yaml`)

Use each dataset's own outcome label, recorded exactly as supplied, with its definition and source. Where the label is derived from a measured value, record the threshold and source. Starting references to **verify**:

| Disease | Typical label | Reference to verify |
|---|---|---|
| Hypertension | diagnosed or measured BP ≥ 140/90 | Indian Guidelines on Hypertension, NP-NCD |
| Diabetes | diagnosed, or fasting glucose ≥ 126 mg/dL, or HbA1c ≥ 6.5 percent | RSSDI, ICMR |
| Stroke | recorded stroke event in the dataset | dataset documentation |
| Obesity | BMI-based class. Use the **Asian-Indian cutoffs** if the label is derived by you (overweight 23 to 24.9, obese 25 or more, verify) | Indian obesity consensus guidance, ICMR |
| CKD | clinician-labelled CKD, or eGFR under 60 or albuminuria | KDIGO as used in Indian guidance, verify |

If a dataset's label uses a different cutoff from the Indian standard (for example WHO BMI 30 for obesity), **keep the dataset's label for training**, record the difference in the model card, and let the rule layer use the Indian cutoffs for the user's own measured values.

Important: most datasets are **cross-sectional**. The label means "has or has had the condition", not "will develop it". Therefore describe output as an **estimated risk profile**, never a forecast. State this in the model card and in the app's "How to read this" text.

### 9.2 Leakage policy (mandatory)

A feature that **defines or nearly defines** a disease's label must not be an input to that disease's model. The rule layer reacts to the entered value directly instead. The audit produces the list per disease, which `config/features.yaml` stores as `excluded_from_model`. Defaults to apply unless the audit shows otherwise:

| Disease | Exclude from that model's inputs |
|---|---|
| Hypertension | systolic and diastolic BP |
| Diabetes | glucose, HbA1c |
| Obesity | BMI, height, weight, waist (if the label is BMI-derived) |
| CKD | creatinine, eGFR, urea, albumin, urine tests that define or almost define the clinician label |
| Stroke | nothing by default, but exclude any post-event variable (for example treatment after stroke) |

Add an automated test that fails if an excluded feature appears in a model's input columns.

If excluding defining features leaves a model with too little signal (OOF AUROC below 0.60), do **not** put the defining feature back silently. Flag it in `docs/OPEN_QUESTIONS.md`, mark the disease `limited_model: true`, and let the rule layer carry that disease's advice.

> An AUROC above 0.95 on real data is a probable leak. Investigate before continuing.

---

## 10. Modelling

### 10.1 Pipelines (per disease, same raw columns)

- **LR pipeline:** median imputation plus missing-indicator columns for features with more than 5 percent missing, standard scaling, one-hot encoding.
- **LightGBM pipeline:** native NaN handling, `category` dtype with **saved category lists**, no scaling.

Save the ordered input column list in the bundle. At inference, reindex to that order and fail loudly on a mismatch.

### 10.2 Logistic regression

L2 (also try elastic net via `saga`), `class_weight` in `{None, 'balanced'}`, `max_iter=2000`, tune `C` on a log grid in CV. Save coefficients with feature names.

### 10.3 LightGBM

Optuna or randomized search, 40 to 60 trials, inside CV only, early stopping (50 rounds) on an inner split.

| Parameter | Range |
|---|---|
| `num_leaves` | 4 to 31 |
| `max_depth` | 3 to 8 |
| `learning_rate` | 0.01 to 0.1 (log) |
| `n_estimators` | up to 1500 with early stopping |
| `min_child_samples` | 20 to 200 |
| `subsample`, `colsample_bytree` | 0.6 to 1.0 |
| `reg_alpha`, `reg_lambda` | 0 to 10 |
| `scale_pos_weight` | None or class ratio |

For `moderate_confidence` data cap `num_leaves` at 8 and `learning_rate` at 0.03. For `low_confidence` data skip LightGBM (LR only).

### 10.4 Blend

```
p_blend = w * p_lgbm + (1 - w) * p_lr
```

Use OOF probabilities. Search `w` from 0 to 1 in steps of 0.05, minimizing OOF Brier score (log loss as tiebreaker). Also fit a stacking logistic regression on the two OOF predictions and keep whichever has the better OOF Brier score. Record the choice. If the blend does not beat the best single model, still ship it if it is not worse, and say so honestly.

### 10.5 Calibration

Fit isotonic regression (Platt scaling if fewer than about 1,000 OOF positives) on OOF blended predictions. Fit **three calibrators**: blend, LR only, LightGBM only (fallback paths need their own).

### 10.6 Fallback

| Situation | Behaviour |
|---|---|
| Both models run | blended, calibrated, `scoring_path: blend` |
| LightGBM fails | LR with its calibrator, `lr_only` |
| LR fails | LightGBM with its calibrator, `lgbm_only` |
| Both fail | `model_unavailable`, rules only |
| Required features missing | `insufficient_data` for that disease |
| LR-only disease (low confidence) | `lr_only` by design |

Every response states the scoring path. Test each path.

### 10.7 Imbalance

Use class weights or `scale_pos_weight`. If reweighting, fit calibrators on OOF predictions of the same reweighted models. Never resample the test set.

### 10.8 Real-world prevalence

If a dataset's prevalence differs strongly from the real population (case-control style or oversampled data), calibrated probabilities will be off. Record the dataset prevalence and, where a credible Indian prevalence is available, apply a **prior-shift (intercept) correction** to the calibrated output and document the source. If no credible figure is available, do not correct, mark `prevalence_caveat: true`, and state that bands are relative.

---

## 11. Risk bands and doctor-visit advice

### 11.1 Risk bands (`config/bands.yaml`)

From the calibrated probability, derived on OOF data:

- `medium` threshold: lowest probability with **OOF sensitivity at least 0.85**.
- `high` threshold: lowest probability with **OOF PPV at least 0.50**, else 0.5.
- Enforce `medium < high`. Document if bands collapse.
- Record thresholds, the sensitivity and PPV they achieve, and the share of people in each band, in `config/bands.yaml` and the model card.

### 11.2 Acute symptoms screen (safety, runs before everything)

The first form step asks whether the person currently has any of: sudden weakness or numbness of the face, arm or leg, sudden trouble speaking or seeing, sudden severe headache, chest pain, severe breathlessness, fainting. If any is ticked:

- skip the models,
- show an **urgent message to seek emergency care now** (India national emergency number 112, and 108 for an ambulance in most states, **verify**),
- save the record with `urgent: true` if the user has consented to storage.

### 11.3 Doctor-visit levels (`config/guidelines.yaml`, rule-driven, not model-driven)

| Level | Meaning | Triggered by |
|---|---|---|
| `emergency` | Seek emergency care now | acute symptoms, or critical entered values |
| `prompt` | See a doctor within about a week | any **high** band, or a clearly abnormal entered value, or multiple medium bands |
| `soon` | Book a routine visit within about a month | any **medium** band, or a borderline entered value |
| `routine` | No urgent need | all low, no abnormal values. Advise healthy habits and periodic check-ups |

The final level is the **maximum** across all diseases and rules. Show it prominently with the specific reasons. The model supplies the band, but the **level mapping is a rule** so it is transparent and testable. Critical value thresholds (for example BP at 180/120 or higher, glucose at 300 mg/dL or higher) must come from a cited source with `verified` flag. Use placeholders flagged `verified: false` until confirmed.

### 11.4 Rules engine (`config/guidelines.yaml`)

All rules are data. Each has:

```yaml
- id: HTN-ABN-001
  condition: "sbp >= 140 or dbp >= 90"
  level: prompt
  advice: "Your entered blood pressure is in a range that needs a doctor's confirmation."
  suggested_check: bp_confirmation
  disease: hypertension
  guideline: "Indian Guidelines on Hypertension"
  citation: "<exact title, year, section>"
  verified: false
```

The engine must:

1. Fire **abnormal-value rules** from entered values. These work even when a model is unavailable.
2. Map each band to doctor-visit levels and a short list of **suggested follow-up checks** (for example blood pressure confirmation for hypertension, fasting glucose or HbA1c for diabetes, serum creatinine, eGFR and urine ACR for CKD, BMI and waist measurement for obesity, blood pressure and risk-factor review for stroke). Keep this list short and conservative. Every item cites a guideline.
3. Apply **interaction rules**, for example: medium or high diabetes or hypertension band raises the priority of kidney checks.
4. Return, for each suggested check: `name`, `reason`, `guideline`, `citation`, `verified`.
5. Show an **"unverified guideline"** badge in the UI and report for any rule with `verified: false`. The user will verify and flip the flags. List unverified rules in the model card.

---

## 12. Explainability (the "reasons")

Per disease and per request, return the **top 3 to 5 contributing factors**, signed (raises or lowers risk).

- LR: coefficient times standardized value.
- LightGBM: SHAP values from `TreeExplainer`, created at load time.
- Blend: combine with the same weight `w`, rank by absolute contribution.
- Map to readable labels from `features.yaml` (for example "age 58", "BMI 31.2", "low physical activity").
- Only explain with values the user actually entered. Never present an imputed value as theirs.
- Do not claim causation. Phrase as "factors that contributed to this estimate".
- Target under about 300 ms per request excluding Gemma.

---

## 13. Report generation (Gemma 4 E4B)

### 13.1 Structured report data (the only input to Gemma)

```json
{
  "disclaimer": "...",
  "overall_visit_level": "prompt",
  "overall_visit_reasons": ["..."],
  "diseases": [
    {"name": "Hypertension", "band": "high", "status": "ok",
     "factors": [{"label": "age 52", "direction": "raises"}],
     "scoring_path": "blend", "prototype_only": false, "population_caveat": true}
  ],
  "suggested_checks": [
    {"name": "Blood pressure confirmation", "reason": "...",
     "guideline": "...", "citation": "...", "verified": false}
  ],
  "notes": []
}
```

### 13.2 Gemma client

- Model `google/gemma-4-E4B-it`, loaded via `transformers` or Ollama behind a swappable interface.
- `enable_thinking=False`, `temperature=0.2`, fixed `max_new_tokens`, deterministic seed where supported.
- System prompt: use only the facts in the JSON, add no medical facts, numbers, tests, drugs or guidelines, do not diagnose, plain calm language, short sections, always include the disclaimer, and state the doctor-visit advice first.
- Fixed Markdown structure: overall advice, then one short section per disease (band and reasons), suggested checks, important note.

### 13.3 Output checker (mandatory, deterministic)

Before display, verify:

1. Every check or test name appears in `suggested_checks`.
2. Every guideline name appears in the data.
3. Every number appears in the data.
4. The visit level and each disease's band in the text match the data.
5. No banned phrases (config list: "you have", "diagnosed", "you will develop", "cure", and similar).
6. The disclaimer is present.

On failure, retry once with a stricter prompt. On a second failure, use the **deterministic template report** (`src/report/template.py`), which renders the same JSON with no language model. The template path must always work with Gemma disabled. Store which generator was used.

### 13.4 Disclaimer text

"This tool estimates risk and suggests when to see a doctor. It is not a diagnosis and does not replace a doctor. Please discuss these results with a qualified healthcare professional."

---

## 14. Known conditions and treatment

Open item. Implement this default (configurable) and record it in `docs/DECISIONS.md` as **provisional**:

- The form asks which of the five conditions the person already has a diagnosis for, and whether on treatment.
- **Training:** where a dataset has a treatment or medication variable, record it. Do not train the risk model on treated patients' measured values as if untreated. Document any rows removed.
- **Inference:** if the user reports an existing diagnosis of a condition, **skip that disease's risk model**. Show "You reported already being under care for this. Please follow your doctor's plan." Still run the other diseases and the interaction rules (for example known diabetes raises the priority of kidney checks).

---

## 15. Authentication, database and privacy

### 15.1 Authentication (Firebase)

- Sign-in with **email and password** and **Google**, using Firebase Authentication.
- The web app signs the user in with the Firebase Web SDK and sends the **ID token** in `Authorization: Bearer <token>` on every API call.
- The FastAPI backend verifies the token with `firebase-admin` on **every** request (`Depends(current_user)`). A missing, expired or invalid token returns 401.
- The patient's identity inside the backend is the Firebase **`uid`**. Never trust a user ID sent in a request body.
- Store the Firebase service account key only in an environment variable or secret manager. Provide `.env.example` with placeholder names. Never commit real values.
- Enable email verification before the first assessment is saved. Set sensible session and token handling (no long-lived tokens in local storage beyond what the SDK manages).

### 15.2 Database (Firestore by default)

All access goes through `src/db/repository.py` (an interface) with a Firestore implementation and an in-memory implementation for tests.

```
users/{uid}
    created_at, consent: {version, accepted_at}, display_name?
users/{uid}/assessments/{assessment_id}
    created_at (UTC), model_bundle_version, guideline_version,
    inputs: { ...validated form values with canonical units... },
    results: [{disease, band, probability, scoring_path, status, factors[]}],
    overall_visit_level, overall_visit_reasons[],
    suggested_checks[],
    report: {text, generator: "gemma" | "template"},
    flags: {urgent, prototype_only[], population_caveat[]}
```

- Store **no more personal data than needed**: the Firebase `uid`, optional display name, and the assessment content. No phone, address or government ID.
- Past records are **immutable snapshots**. Never recompute an old record with a newer model. Each stores the bundle and guideline versions it used so it stays interpretable.
- Indexes for listing a patient's assessments by `created_at` descending, with pagination.
- **Firestore security rules** (`firebase/firestore.rules`) deny all direct client access. The client reads and writes only through the API.

```
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    match /{document=**} {
      allow read, write: if false;
    }
  }
}
```

### 15.3 Ownership and isolation

- Every repository call takes the verified `uid`. Queries are always scoped to `users/{uid}/...`.
- **A patient must never be able to read, list, change or delete another patient's data.** Write a test with two users to prove it.

### 15.4 Consent, retention and deletion

- Show a consent screen before first use. It explains what is stored, why, who can see it (only the patient), and that records are **not** used to train models and are not shared. Store the consent version and time.
- The patient can **delete a single record** and **delete their whole account and all data** from the app. Deletion removes Firestore data and the Firebase Auth user.
- Offer a "do not save this assessment" option that runs the assessment without storing it.
- Do not log request bodies or health values. Log only request IDs, status codes and timings.
- Use HTTPS only. Restrict CORS to the known frontend origin. Add basic rate limiting on `/assess`.
- Write `docs/PRIVACY.md` describing the data stored, the controls above, and a clear note that **legal compliance (for example India's Digital Personal Data Protection Act, 2023) is not guaranteed by this code and needs a proper review** before real patient use.

---

## 16. API

All endpoints require a valid Firebase ID token unless stated.

| Method and path | Purpose |
|---|---|
| `POST /assess` | Validate the form, run acute-symptom check, models, rules, explanations, report. Saves the record unless `save: false`. Returns the full result. |
| `GET /assessments` | The caller's past assessments, newest first, paginated, with summary fields. |
| `GET /assessments/{id}` | One full past record (owner only). |
| `DELETE /assessments/{id}` | Delete one record (owner only). |
| `GET /me/prefill` | Stable fields from the latest record (for example sex, height, family history) to prefill the form. |
| `DELETE /me` | Delete the account and all data. |
| `GET /form-config` | The form definition from `form_fields.yaml` (public). |
| `GET /guidelines` | Rules with citations and verified flags (public). |
| `GET /health` | Bundle version, available scoring paths, Gemma availability (public, no sensitive data). |

Request bodies are validated with pydantic models generated from `form_fields.yaml`. Return clear field-level errors. Out-of-range values are rejected. Missing optional fields are accepted.

---

## 17. Frontend (React)

Screens:

1. **Sign in / sign up** (Firebase). Email verification notice.
2. **Consent** (first login).
3. **New assessment**, one short multi-step form, built from `/form-config`:
   - Step 0: acute symptoms check.
   - Then sections (basics, body measures, lifestyle, history, labs) with units, help text and "I don't know" where allowed.
   - Prefill stable fields from `/me/prefill`.
   - A "save this assessment" toggle, on by default.
4. **Result page**:
   - Overall **doctor-visit advice** at the top, color and wording by level (no alarming wording unless `emergency`).
   - Five **disease cards**, each with the band, the reasons, and any caveat badge (`prototype-grade`, `non-Indian data`, `unverified guideline`, `not enough information`).
   - Suggested checks with guideline and citation.
   - The report text from Gemma (or the template).
   - The disclaimer, always visible.
5. **History**: list of past assessments with date, overall level and per-disease bands. Open a past record. Show a simple **trend** of bands over time per disease when there are two or more records. Delete a record. Delete account.
6. A short **"How to read this"** page: risk is an estimate, not a diagnosis, what bands mean, what the tool cannot do.

Requirements: mobile-friendly, keyboard accessible, readable contrast, plain language, no jargon without explanation.

---

## 18. Testing

| Area | Tests |
|---|---|
| Units and eGFR | Conversions, round trips, published eGFR examples |
| Form derivation | Uses training data only (assert no test row IDs are read), respects the 40 percent missingness rule |
| Split | Deterministic with seed 42, ratio 80:20 within 1 percent, stratified (positive rate within 1 point), **no group overlap**, no ID overlap |
| Leakage | No excluded feature in any model's inputs |
| Pipelines | Train and serve column order identical, unseen category and NaN handled |
| Blend and calibration | Weight within 0 to 1, outputs within 0 to 1, calibrators monotone |
| Fallback | Every path in Section 10.6 returns the right `scoring_path` |
| Bands | Ordered thresholds, every probability maps to one band |
| Rules | Each rule fires on a crafted case and not on a negative one. Level is the maximum across diseases. Acute symptoms bypass the models. |
| Report checker | Passes a faithful report, fails reports with an invented test, number, guideline, wrong band or banned phrase |
| Template | Renders with Gemma disabled |
| Auth | No token returns 401, invalid or expired token returns 401, verified token works (use the Firebase emulator) |
| **Isolation** | User A cannot read, list, edit or delete user B's assessments or account |
| Persistence | Saved record round-trips, `save: false` stores nothing, delete removes the record, delete account removes everything |
| Privacy | Logs contain no health values |
| API | Happy path, invalid input, partial input, pagination |

Provide a fixture of about 10 clearly named **synthetic test profiles** (healthy, high BP, high glucose, obese, kidney-risk, mixed, treated, missing fields, out of range, acute symptoms). They are for tests only and never for training.

---

## 19. Reproducibility and artifacts

- One command per stage: `audit_data.py`, `derive_form.py`, `build_dataset.py`, `train.py --disease all`, `evaluate.py`, `make_model_card.py`.
- `training.yaml` holds the split ratio (`0.8` and `0.2`), seed, CV settings and search budget.
- The **model bundle** `artifacts/<version>/` stores, per disease: LR pipeline, LightGBM pipeline (if used), blend config, three calibrators, band thresholds, ordered input columns, category lists, SHAP background, metrics summary, flags (`prototype_only`, `population_caveat`, `prevalence_caveat`, `low_confidence`, `limited_model`), library versions, git commit and dataset file hashes.
- A version mismatch on load must raise a clear error and trigger the LR-only or rules-only fallback, not a crash.
- `docs/MODEL_CARD.md` is generated and includes, per disease: intended use, dataset and role, population, label definition and limits, final input features, metrics with confidence intervals, calibration, known failure modes, all flags, and the list of unverified guidelines.

---

## 20. Documentation to produce

`README.md` (setup, Firebase project and emulator setup, environment variables, where to put datasets, commands, how to verify guidelines), `docs/INPUT_DECISION.md`, `docs/DATA_AUDIT.md`, `docs/DATA_DICTIONARY.md`, `docs/MODEL_CARD.md`, `docs/PRIVACY.md`, `docs/DECISIONS.md`, `docs/OPEN_QUESTIONS.md`.

---

## 21. Build order

1. Scaffold the repo, configs, `seed_everything`, `.env.example`.
2. Run the **data audit**. Write `DATA_AUDIT.md` and `OPEN_QUESTIONS.md`. Assign roles. Handle synthetic-data flags (Section 7.4).
3. Harmonize, build labels, apply leakage exclusions.
4. Build the **80:20 split** and pass the split tests. Lock the test sets.
5. Run `derive_form.py` on training data. Produce `form_fields.yaml` and `INPUT_DECISION.md`.
6. Build pipelines, tuning, OOF predictions, blend, calibrators, fallback, bands.
7. Evaluate **once** on test sets. Generate reports and the model card.
8. Build the rules engine, `guidelines.yaml`, acute symptom screen and doctor-visit levels.
9. Build explanations, report data, Gemma client, checker and template.
10. Build the repository layer, Firebase auth dependency and Firestore implementation with emulator tests.
11. Build the API.
12. Build the React frontend and connect it to Firebase Auth and the API.
13. Run the full test suite, including isolation and privacy tests. Run `ruff`.
14. Write the documentation and a final summary.

---

## 22. Acceptance checks (all must pass)

- [ ] Audit exists and every dataset has a role and a reason. Synthetic flags were raised, not hidden.
- [ ] `form_fields.yaml` and `INPUT_DECISION.md` exist, derived from training data only, about 25 fields or fewer.
- [ ] Split is 80:20, stratified, group-safe, deterministic, IDs saved.
- [ ] Test data was never used for tuning, imputation, scaling, feature selection, blend weights, calibration or thresholds (automated guard).
- [ ] Leakage test passes for all five models.
- [ ] Per-disease LR, LightGBM and blend metrics with confidence intervals on the test set, plus calibration plots and ECE.
- [ ] All fallback paths tested.
- [ ] Acute symptoms bypass the models and show an emergency message.
- [ ] Doctor-visit level is rule-driven, shown prominently, and equals the maximum across diseases and rules.
- [ ] Every suggested check shows a guideline and citation. Unverified rules are clearly marked.
- [ ] Report checker rejects invented content. Template fallback works with Gemma disabled.
- [ ] Firebase login works. Every endpoint except the public ones rejects missing or invalid tokens.
- [ ] A user can see past assessments, open one, delete one and delete their account. **Cross-user isolation test passes.**
- [ ] Firestore rules deny all direct client access.
- [ ] No health values in logs. No secrets in git.
- [ ] No cost or price code anywhere.
- [ ] Model card and app state population, prevalence and prototype caveats honestly.
- [ ] A clean clone can run the pipeline and the app with the documented commands.

---

## 23. Questions Claude Code must raise rather than decide

Record in `docs/OPEN_QUESTIONS.md` and continue with the stated default:

1. Roles and quality flags after the audit, especially any synthetic or oversampled dataset.
2. The final form field list after Section 6 (the user reviews `INPUT_DECISION.md`).
3. Verification of every guideline threshold, critical value and citation.
4. The treated-patient and known-condition policy (Section 14).
5. Whether a credible Indian prevalence figure can be used for prior-shift correction (Section 10.8).
6. Band thresholds if the sensitivity and PPV targets conflict.
7. Whether Gemma runs through `transformers` or Ollama on the target machine.
8. Whether to use Firestore or move to Postgres for the database.
9. Legal and privacy review before real patient data is collected.

---

## 24. Honest limitations (state in the README, model card and app)

- Most datasets are cross-sectional. The models estimate a **risk profile** resembling people who have a condition. They do not forecast the future and do not diagnose.
- A disease's model may be trained on non-Indian or partly synthetic data. Such diseases carry visible caveats until validated on Indian data.
- When a defining value (for example BP for hypertension) is excluded from a model to avoid leakage, the **rule layer** reacts to that value directly.
- Small datasets give wide confidence intervals and lower trust.
- Guideline thresholds and citations are only as reliable as their verification status.
- This tool does not replace clinical judgement or emergency care.
