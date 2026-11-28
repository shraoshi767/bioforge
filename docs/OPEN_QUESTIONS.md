# Open questions

Each item states the default in use until it is answered.

## Data quality and roles

1. **Kidney model (important).** The UCI comparison group has almost no diabetes, high blood
   pressure, poor appetite or swelling, so one "yes" answer pushes the estimate very high.
   *Default:* ship it marked prototype-grade. Would you rather run kidney advice from rules only?
2. **Obesity.** The interim US model is weak without body measures and most people fall in medium
   or high. *Default:* ship it marked prototype-grade; the BMI rule gives the dependable signal.
   Apply for NFHS-5 (registration with the DHS Program) to replace it.
3. **Stroke source** is undisclosed and BMI is missing unevenly. *Default:* prototype-grade.
4. **Hypertension and diabetes** use US self-reported data. Can an Indian source with measured
   blood pressure and glucose be obtained?
5. The BRFSS column meanings and the CC licence terms of the Kaggle extracts need checking against
   the original documentation. *Default:* commonly published meanings.
6. The three `share.google` links and the Kaggle page could not be read. Are the four files in the
   folder the ones you meant?
7. Stroke `avg_glucose_level`: fasting, random or average? CKD `bp`: systolic or diastolic?
   *Default:* excluded from models.

## Form

8. Please review `INPUT_DECISION.md`: the final field list, and the limit of 27.

## Clinical verification (nothing is verified yet)

9. Every threshold and citation in `config/guidelines.yaml`, including section numbers.
10. Critical values: blood pressure 180/120, glucose 300 and below 54 mg/dL, as emergencies.
11. Emergency numbers 112 and 108.
12. Borderline ranges (blood pressure 130-139/85-89, fasting glucose 100-125, HbA1c 5.7-6.4) may
    come from non-Indian guidance; confirm which Indian document supports each, or remove it.
13. eGFR test values were worked from the published CKD-EPI 2021 equation; compare them with an
    independent calculator.
14. The rule that two or more medium bands mean "within about a week".

## Policy and deployment

15. Known conditions and treatment (spec 14): is skipping the model right? *Default:* yes.
16. Is there a credible Indian prevalence figure per disease for prior-shift correction?
    *Default:* none applied.
17. Band thresholds where the sensitivity and PPV targets conflict (decisions M2 to M4).
18. Gemma through Ollama or transformers on the target machine? *Default:* Ollama.
19. Firestore or Postgres? *Default:* Firestore.
20. Legal and privacy review before real patient data is collected.
