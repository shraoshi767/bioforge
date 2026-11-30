# Decisions

Dated 2026-11-28 unless noted. "User" means the project owner's answer; everything else is a
default chosen during the build and open to change.

## Data

| # | Decision | Why |
|---|---|---|
| D1 | **User:** CKD uses the UCI Indian dataset (id 336), downloaded for this build | The supplied BD-KDD file shows no relationship between any column and the label |
| D2 | **User:** hypertension uses BRFSS 2015 `HighBP` | No hypertension dataset was supplied |
| D3 | **User:** obesity uses BRFSS 2015 BMI (after asking for Indian options, none ready to use) | The supplied obesity file is mostly synthetic |
| D4 | Three diseases share one file, a **deviation** from "five individual datasets" | Consequence of D2 and D3 |
| D5 | Obesity label is BMI >= 25 (Asian-Indian cutoff) | Spec 9.1 for derived labels |
| D6 | Diabetes: prediabetes rows removed | Neither clearly positive nor negative |
| D7 | Adults only (18+). Stroke: one "Other" sex row removed | The app is for adults; one row cannot be stratified |
| D8 | UCI rows with doubled commas are repaired by dropping the empty token | Otherwise columns shift; counted in the audit |
| D9 | Stroke `avg_glucose_level` and CKD `bp` are not model inputs | Measurement type is undefined (spec 6.4) |
| D11 | **2026-11-29, user asked for a better stroke model:** the Kaggle stroke file is withdrawn and stroke uses the CDC BRFSS 2023 annual file | A 2026 audit (Gibson et al., BMC Medicine, doi 10.1186/s12916-026-04981-y, read as the medRxiv preprint) could not establish where the Kaggle data came from; it had 198 training positives. This replaces D9 for stroke, and the stroke part of D7 |
| D12 | Stroke codes: pregnancy-only and borderline blood pressure and diabetes answers count as no; "don't know" and "refused" become missing, and such stroke answers are removed. Survey weights are not applied | Matches the survey's own yes definitions; same unweighted approach as the other models |
| D13 | BRFSS 2025 is used only to check the frozen stroke model | 2024 did not ask about blood pressure or cholesterol |
| D14 | **2026-11-30, user asked for a popular US kidney dataset in place of the current one:** CKD uses CDC NHANES 2011-2018 (four cycles) and replaces D1. CKD is defined from the measured tests (eGFR below 60 by CKD-EPI 2021, or urine albumin-to-creatinine ratio of 30 mg/g or more), as in the CDC CKD Surveillance System. NHANES 2021-2023 is used only to check the frozen model | NHANES is the standard US source for kidney disease prevalence, has about 20,000 adults with both tests, and catches the many people never told they have CKD. A survey self-report (BRFSS) would only find diagnosed cases. The UCI hospital sample had 304 training rows and 62 percent CKD |
| D15 | NHANES rows removed: under 18, pregnant, and people who say a doctor told them they have weak or failing kidneys (the app does not score them). One visit's tests, not repeated after 3 months. Survey weights are not applied. Age 80 and over is coded as 80 by NHANES, so the model caps age at 80 | Pregnancy changes the urine test. Same unweighted approach as the other models |
| D10 | Before the split existed, quick cross-validated checks ran on **whole files** to judge data quality and choose sources | Disclosed because it touched rows that later became test rows. No tuning or feature choice used those results |

## Features and form

| # | Decision | Why |
|---|---|---|
| F1 | Features whose missing rate differs between classes by more than 10 points are excluded | A blank would reveal the label (UCI CKD laboratory values; stroke BMI) |
| F9 | **User:** stroke leaves out self-rated health, walking difficulty and unwell days | Likely after-effects of a stroke. In a check on 2015 survey training rows they raised AUROC from about 0.80 to 0.83 |
| F10 | Heavy drinking is excluded from the stroke model (found by checking answers one at a time, before the test set was opened) | In the first trained model "yes" never raised the estimate and often lowered it, consistent with people cutting down after a stroke. It added almost nothing (AUROC 0.0002) |
| F2 | Form limit set to 27 ("about 25") | At 25, smoking and heart disease were cut, leaving the stroke model with age and blood pressure only |
| F3 | Kept features are added back when the reduced set is worse than the full set | Correlated features can each look unnecessary |
| F4 | Socio-demographic and healthcare-access columns stay out | No gain of 0.01 AUROC (see INPUT_DECISION.md); access columns reflect detection |
| F5 | `known_hypertension` etc. come from one "already told" question, plus a treatment question | Fewer fields; implements spec 14 |
| F6 | **Provisional (spec 14):** a reported condition, treated or not, skips that disease's model. The message differs for treated and untreated | A risk estimate for a known condition is not meaningful |
| F7 | No source dataset records treatment, so no training rows were removed for treatment | Nothing to filter on |
| F8 | Unknown glucose sample time is treated as random by the rules and ignored by the CKD model | Avoids applying fasting thresholds to a non-fasting value |

## Modelling

| # | Decision | Why |
|---|---|---|
| M1 | Split: one fold of `StratifiedGroupKFold(5)`; groups are identical candidate-input rows | Deterministic, stratified, no identical input on both sides |
| M2 | "Medium threshold: lowest probability with sensitivity >= 0.85" is read as the **highest** threshold that still reaches 0.85 | The literal reading always gives the lowest probability |
| M3 | Medium threshold is capped at 0.50 | On the CKD data the sensitivity rule gave about 0.97; nobody at 50% or more should be called low |
| M4 | If the high threshold is not above medium, the PPV target rises to min(0.9, max(0.5, 1.5 x base rate)) | Common conditions meet PPV 0.5 trivially |
| M5 | No prior-shift correction | No verified Indian prevalence figure |
| M6 | `prototype_only`: obesity (interim source), stroke (undisclosed source), CKD (unrepresentative comparison group), and any model with AUROC above 0.95 | Spec 7.4 and 9.2 |
| M10 | **User:** stroke's High band is relative: the lowest threshold above medium whose flagged group has at least 3 times the average stroke rate (`bands.relative_high`). A deviation from spec 11.1 | Stroke is too rare for half of any flagged group to have had one, so the High band was always empty. Shown in the app as "relative bands only" |
| M11 | Stroke is no longer `prototype_only` (changes M6) | The source is now an official, documented survey. The non-Indian and relative-band caveats remain |
| M12 | Stroke's LightGBM is constrained so that older age or a reported risk factor never lowers the estimate, and being active never raises it (`lightgbm.monotone`) | Without it, answering yes to high cholesterol lowered some estimates by up to 6.6 points. Chosen on training data, before the test set was opened. BMI and smoking are unconstrained |
| M7 | LightGBM fills a gap with the training median only for columns that had no gaps in training | Otherwise LightGBM silently treats the gap as zero |
| M8 | Calibrators and stacker are stored as plain numbers | They load under any library version |
| M9 | CKD random glucose removed from the model after a profile check on the first bundle (before any test-set evaluation) | With the sugar value blank, an all-healthy answer set scored 0.58 ("high"); with a value of 90, 0.06. Both pipelines had learned the blank. Glucose still drives the rules |

## Application

| # | Decision | Why |
|---|---|---|
| A1 | Added `GET /me` and `POST /me/consent` | Needed for the consent screen (not in spec 16) |
| A2 | An emergency answer is returned even without consent or with an invalid form | Safety first. It is saved only with consent |
| A3 | The emergency report always uses the template | It must be immediate and fixed |
| A4 | The report checker also rejects medicine names, spelled-out quantities, unknown sections, missing reasons and a reversed factor direction (when stated right after the factor) | Stricter than spec 13.3. It is a pattern check: it cannot catch every possible rewording |
| A5 | Report writer is Ollama `gemma4:e4b` by default; `transformers` is optional | 16 GB machine; swappable (spec 13.2) |
| A6 | Browser sign-in uses session persistence | Safer on shared devices |
| A7 | Firestore is the database | Spec default |
| A11 | **User:** the emergency-symptom screen is removed from the app entirely, and the "About you" step is gone (age and sex now open the health history step) | Testers read the symptom boxes as ordinary questions. **Deviates from spec 11.2** and its acceptance check. The API still accepts `acute_symptoms`. Critical entered values still give emergency advice. Restore a symptom warning before any use with real patients |
| A12 | **User:** each condition shows its estimated probability as a percentage in a circle, with an explanation. 0 and 100 are shown as "<1%" and ">99%" | The probability reflects each dataset's mix of cases, not real prevalence in India |
| A10 | **User:** sign-in is hidden for now so work can focus on the models (`AUTH_ENABLED=false`, local only). The login, consent and verification code is kept | Temporary. The spec's authentication requirements apply again before any wider use |
| A8 | ~~The obesity card says the entered BMI outweighs the estimate whenever height and weight are given~~ Replaced by A21 | The model excludes body measures, so its band can contradict a measured BMI |
| A9 | When an entered value trips a rule for a condition, that condition's card says to follow the value-based advice whatever the band says | A profile with BP 158/96 or HbA1c 8.1 otherwise showed a plain "Low" card |
| A13 | **User:** new front end from a supplied design: dark video backgrounds, liquid-glass surfaces, Instrument Serif and Barlow (replaced, see A14), Framer Motion, applied to every page with health wording. Built in the existing Vite app (React 19, `framer-motion` 11.18.2, plain CSS) instead of the design's CDN scripts. Invented figures and partner names were not used. Band colours are blue, amber and red | In-browser Babel and third-party scripts would run on a page holding health answers. Replaces the floral design |
| A14 | **User:** every font is replaced with the one in a supplied "Marigold / YEMILA" image. The font could not be identified (no exact match among Google Fonts renders), so **Sniglet**, the closest free lookalike by eye, is used for all text | A substitute, not the supplied font. Change `--font` and the font link in `web/index.html` if the real file or name turns up |
| A15 | **User:** five insight features added on top of the core pipeline, without changing any band, probability or visit level (`src/insights/`, `config/insights.yaml`) | Requested as additions that keep the core architecture. Spec rule 8: recorded here |
| A16 | Most useful next answer (`POST /insights`): blank answers that block an estimate first, then blank optional answers scored across every possible value (largest spread first, prototype-grade models after the others), then missing measured values for the rules. Numeric answers are never probed | Probing numbers would need invented value grids |
| A17 | What changed since the last check (`GET /assessments/{id}/changes`): compares two stored snapshots only, never rescores, and says when the model versions differ | Past records are immutable (spec 15.2) |
| A18 | Answers linked to several conditions: reuses the what-if levers and candidate changes (`favourable_changes`, extracted from the simulator without changing its behaviour) and counts the conditions whose estimate is lower. Wording describes the data, never what a change will do | Same safeguards as the simulator |
| A19 | Peer comparison: `scripts/build_peer_reference.py` scores the **training** rows with the shipped calibrated model and stores only 101 percentiles per age band and sex (`peer.json`, no rows). Groups under 500 people fall back to everyone. In-sample, so slightly narrower than on new people; US data, stated in the app | A relative position is easier to read than a raw percentage, especially with relative bands |
| A20 | Answer-consistency checks: data-entry plausibility checks (blood pressure order, extreme BMI, waist vs BMI, likely mmol/L sugar, discordant HbA1c and fasting sugar, eGFR far from creatinine, excellent health with many unwell days). They run through the safe rule evaluator, are saved with the record, and never change advice | They are not clinical thresholds, so they live in `config/insights.yaml`, not `guidelines.yaml` |
| A21 | **2026-11-30, user: obesity was not shown accurately.** When height and weight are given, the obesity card is the measured BMI and its range (the same BMI rules that give the advice: obesity range = High, overweight = Medium, otherwise Low), with no percentage. The survey model is used only when height or weight is missing. The measured band does not add an "estimated risk of obesity" reason and is left out of the peer comparison, the next-answer probes and the shared-lever counts | The model never sees BMI, so a BMI of 22.7 was shown as "moderate risk" and 35.2 as only "medium", next to a rule that said obesity range |
