# Open questions

Each item states the default in use until it is answered.

## Behaviour that needs your decision (found after training)

1. **Kidney model.** Any single "yes" (diabetes, high blood pressure, anaemia, poor appetite or
   swelling) can push the estimate near 1.0, because the comparison group in the data has almost
   none of these. On the test set, sensitivity at the medium threshold was 0.79 (target 0.85) and
   a quarter of the low band had kidney disease. Blood sugar was removed from the model after
   blanks made a healthy person high risk. *Default:* shipped as prototype-grade.
   **Recommendation:** run kidney advice from rules only until better data is available.
2. **Obesity drives over-referral.** Most people fall in medium or high, because the label is
   common in this data and the model cannot see body measures. A man of 45 with a normal BMI is
   told to book a routine visit, and obesity plus one other medium band means "within about a
   week". *Default:* follows the spec (any medium band raises the level).
   **Recommendation:** when height and weight are entered, let the BMI rules alone set the level
   for obesity.
3. **Younger people are often missed.** At the medium threshold, test sensitivity at ages 18-39
   was 0.34 for hypertension and 0.42 for diabetes, and 0.19 for stroke. Should
   thresholds differ by age, or should this stay a stated limitation? *Default:* limitation.
4. **Stroke high band** is now relative (decision M10): about 1 in 5 people in the data reach it,
   and about 1 in 8 of them report a stroke. Any high band means "see a doctor within about a
   week". Should a relative high lead to a less urgent visit? Should a clinician set what High
   means? *Default:* the spec's rule applies unchanged.

**Before any real use:** the app no longer asks about sudden emergency symptoms (decision A11).
How should it warn someone with chest pain or stroke signs?

## Data quality and roles

5. The kidney comparison group is unrepresentative (see above). Can a community-based Indian
   kidney dataset be obtained?
6. **Obesity** uses an interim US source. Apply for NFHS-5 (registration with the DHS Program).
7. **Stroke** uses US self-reported data about past strokes (decision D11). Can a dataset that
   follows Indian adults forward until a first stroke be obtained?
8. **Hypertension and diabetes** use US self-reported data. Can an Indian source with measured
   blood pressure and glucose be obtained?
9. The BRFSS column meanings and the CC licence terms of the Kaggle extracts need checking against
   the original documentation. *Default:* commonly published meanings.
10. The three `share.google` links and the Kaggle page could not be read. Are the four files in the
   folder the ones you meant?
11. CKD `bp`: systolic or diastolic? *Default:* excluded from the model.

## Form

12. Please review `INPUT_DECISION.md`: the final field list, and the limit of 27.

## Clinical verification (nothing is verified yet)

13. Every threshold and citation in `config/guidelines.yaml`, including section numbers.
14. Critical values: blood pressure 180/120, glucose 300 and below 54 mg/dL, as emergencies.
15. Emergency numbers 112 and 108.
16. Borderline ranges (blood pressure 130-139/85-89, fasting glucose 100-125, HbA1c 5.7-6.4) may
    come from non-Indian guidance; confirm which Indian document supports each, or remove it.
17. eGFR test values were worked from the published CKD-EPI 2021 equation; compare them with an
    independent calculator.
18. The rule that two or more medium bands mean "within about a week".

## Policy and deployment

19. Known conditions and treatment (spec 14): is skipping the model right? *Default:* yes.
20. Is there a credible Indian prevalence figure per disease for prior-shift correction?
    *Default:* none applied.
21. Band thresholds where the sensitivity and PPV targets conflict (decisions M2 to M4).
22. Gemma through Ollama or transformers on the target machine? *Default:* Ollama.
23. Firestore or Postgres? *Default:* Firestore.
24. Legal and privacy review before real patient data is collected.
