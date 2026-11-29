# Build summary and acceptance checks

2026-11-28; stroke model replaced 2026-11-29. Model bundle `20261129-175050`.

**The application works end to end on a local machine. It is not ready for real patients:** the
data is mostly not Indian, several models have serious limits, and no clinical rule is verified.

## Test-set results

Held-out 20 percent. Models and thresholds were frozen before evaluation. Intervals are 95 percent
bootstrap. Full tables are in [MODEL_CARD.md](MODEL_CARD.md).

| Disease | Test n (positives) | AUROC | Sensitivity at medium | Main limit |
|---|---|---|---|---|
| Hypertension | 50,737 (21,766) | 0.807 (0.804 to 0.811) | 0.85 | US self-report; 0.34 sensitivity at ages 18-39 |
| Diabetes | 49,810 (7,069) | 0.832 (0.827 to 0.836) | 0.85 | US self-report; 0.42 sensitivity at ages 18-39 |
| Stroke | 86,369 (3,669) | 0.798 (0.792 to 0.805) | 0.85 | US self-report of past stroke; 0.19 sensitivity at ages 18-39 |
| Obesity | 50,736 (36,320) | 0.718 (0.713 to 0.722) | 0.94 (specificity 0.23) | Interim US source; weak without body measures |
| Chronic kidney disease | 77 (47) | 0.894 (0.833 to 0.953) | 0.79 | Unrepresentative comparison group |

The blend did little: for hypertension, diabetes, stroke and obesity it is LightGBM alone, and for
kidney disease logistic regression alone.

## Stroke model replacement (2026-11-29)

The earlier Kaggle stroke file was withdrawn because its origin could not be established (decision
D11). The new model uses the CDC BRFSS 2023 file: 345,480 training rows with 14,681 strokes, against
3,402 rows with 198. Inputs went from 4 to 9: age, BMI, smoking, high blood pressure, high
cholesterol, diabetes, heart disease, kidney disease and physical activity.

Both models scored on the same 74,243 new test rows:

| Measure | New | Previous |
|---|---|---|
| AUROC | 0.796 (0.789 to 0.804) | 0.745 (0.737 to 0.753) |
| Calibration error | 0.001 | 0.042 |
| Sensitivity at medium | 0.85 | 0.90 |
| Specificity at medium | 0.58 | 0.42 |
| Share placed in high | 20% | 0% |

- On the 2025 survey (354,950 rows, used for no choice) AUROC was 0.794.
- Of test rows in each band, the share reporting a stroke was 1.1% (low), 5.0% (medium) and 12.4%
  (high).
- **Weak at young ages:** at 18-39 only 19% of people with a stroke reached medium.
- The previous model's 0.817 came from a different, smaller dataset and is not comparable.
- A high stroke band now triggers "see a doctor within about a week" for about 1 in 5 people in the
  data. See open question 4.

## Verification run

| Check | Result |
|---|---|
| Python tests, with Firebase Auth and Firestore emulators (2026-11-29) | 229 passed |
| Lint (`ruff`) and web type-check and build | Passed |
| Clean copy: fresh installs, audit, split (2026-11-28, before the stroke change) | Passed; all five splits identical |
| Browser walk-through (Chrome, sign-in off, 2026-11-29) | Passed, desktop and phone widths, no console errors |
| Gemma 4 E4B reports on 8 synthetic profiles | All 8 passed the checker, about 15 to 40 s each when loaded |

## Acceptance checks (spec section 22)

| Check | Status | Note |
|---|---|---|
| Audit, role and reason per dataset; synthetic flags raised | Pass | Two supplied files rejected |
| Form derived from training data, about 25 fields or fewer | Pass with deviation | 27 fields (decision F2) |
| 80:20, stratified, group-safe, deterministic, IDs saved | Pass | |
| Test data never used for fitting or choices; automated guard | Pass with disclosures | Source choice and the file audit looked at whole files before the split (D10). A second evaluation run redrew plots; metrics identical. Stroke choices (F9, F10, M10, M12) were made before its new test set was opened |
| Leakage test for all five models | Pass | |
| Metrics with intervals, calibration plots, ECE | Pass | |
| All fallback paths | Pass | |
| Acute symptoms bypass models | **Fails in the app** | Removed from the interface at the owner's request (decision A11); the API still does it. Restore before real use |
| Rule-driven visit level equals the maximum | Pass | See open question on obesity over-referral |
| Checks show guideline and citation; unverified marked | Pass | **Nothing is verified** |
| Report checker and template fallback | Pass | Pattern checks cannot catch every rewording |
| Firebase login; private endpoints reject bad tokens | Pass on emulator | Google sign-in and a real project not tested |
| History, delete record, delete account, isolation | Pass | |
| Firestore rules deny direct client access | Pass | Tested on the emulator |
| No health values in logs; no secrets in git | Pass | |
| No cost or price code | Pass | |
| Caveats stated in model card and app | Pass | |
| Clean clone runs pipeline and app | Partly checked | Form derivation, training and evaluation were not rerun in the clean copy |

## Faults found and fixed during testing

- Every assessment request failed with a server error (request model definition).
- The first kidney model rated a healthy person high risk when blood sugar was blank.
- Report text could repeat question wording containing a banned phrase; the checker accepted an
  invented guideline name.
- Gemma reports omitted the reasons.
- "Start a new check" kept the previous measurements.
- A "Low" card could appear beside entered values that were clearly raised; a warning was added.

## Next steps for the project team

1. Decide the kidney and obesity questions at the top of [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md).
2. Have a clinician verify `config/guidelines.yaml`.
3. Obtain Indian data (NFHS-5 first).
4. Create a real Firebase project and test Google sign-in.
5. Complete a privacy and legal review before collecting real patient data.
