# Data dictionary

## Model features (canonical)

| Name | Type | Unit | Allowed | Categories |
|---|---|---|---|---|
| age | numeric | years | [18, 110] |  |
| sex | categorical |  |  | female, male |
| bmi | numeric | kg/m2 | [12, 90] |  |
| smoking_status | categorical |  |  | never, former, current |
| ever_smoked | binary |  |  |  |
| heavy_alcohol | binary |  |  |  |
| physically_active | binary |  |  |  |
| eats_fruit_daily | binary |  |  |  |
| eats_vegetables_daily | binary |  |  |  |
| general_health | numeric |  | [1, 5] |  |
| physical_unhealthy_days | numeric | days | [0, 30] |  |
| mental_unhealthy_days | numeric | days | [0, 30] |  |
| difficulty_walking | binary |  |  |  |
| known_high_bp | binary |  |  |  |
| known_high_cholesterol | binary |  |  |  |
| known_diabetes | binary |  |  |  |
| known_heart_disease | binary |  |  |  |
| known_ckd | binary |  |  |  |
| previous_stroke | binary |  |  |  |
| poor_appetite | binary |  |  |  |
| pedal_edema | binary |  |  |  |
| known_anemia | binary |  |  |  |
| hemoglobin | numeric | g/dL | [3, 22] |  |
| packed_cell_volume | numeric | percent | [9, 70] |  |
| white_cell_count | numeric | cells/cumm | [1000, 60000] |  |
| red_cell_count | numeric | million/cumm | [1, 9] |  |
| sodium | numeric | mEq/L | [100, 180] |  |
| potassium | numeric | mEq/L | [1.5, 10] |  |
| random_glucose | numeric | mg/dL | [20, 1000] |  |

## Form fields

| Name | Question | Canonical unit | Other units | Range |
|---|---|---|---|---|
| age | Age | years |  | 18 to 110 |
| sex | Sex |  |  |  |
| diagnosed_conditions | Has a doctor already told you that you have any of these? |  |  |  |
| treated_conditions | Are you on treatment for any of them? |  |  |  |
| known_heart_disease | Has a doctor ever told you that you have heart disease or had a heart attack? |  |  |  |
| known_high_cholesterol | Has a doctor ever told you that your cholesterol is high? |  |  |  |
| known_anemia | Have you been told you are anaemic (low blood count)? |  |  |  |
| height_cm | Height | cm | in | 100 to 230 |
| weight_kg | Weight | kg | lb | 25 to 300 |
| waist_cm | Waist size | cm | in | 40 to 200 |
| smoking_status | Do you smoke tobacco? |  |  |  |
| heavy_alcohol | Do you drink heavily? |  |  |  |
| physically_active | In the past 30 days, did you exercise or do physical activity outside your job? |  |  |  |
| eats_fruit_daily | Do you eat fruit at least once a day? |  |  |  |
| general_health | In general, your health is |  |  |  |
| physical_unhealthy_days | Days in the past 30 when your physical health was not good | days |  | 0 to 30 |
| difficulty_walking | Do you have serious difficulty walking or climbing stairs? |  |  |  |
| poor_appetite | Has your appetite been poor recently? |  |  |  |
| pedal_edema | Do your feet or ankles swell? |  |  |  |
| sbp | Upper blood pressure number (systolic) | mmHg |  | 60 to 280 |
| dbp | Lower blood pressure number (diastolic) | mmHg |  | 30 to 180 |
| glucose | Blood sugar (glucose) | mg/dL | mmol/L | 20 to 1000 |
| glucose_type | When was that sugar test taken? |  |  |  |
| hba1c | HbA1c | percent |  | 3 to 20 |
| creatinine | Serum creatinine | mg/dL | umol/L | 0.1 to 30 |
| egfr | eGFR | mL/min/1.73m2 |  | 1 to 200 |
| urine_protein | Urine protein (albumin) on a dipstick |  |  |  |

## Notes

- BRFSS ages are 5-year bands. A user's age is converted to the band midpoint for the hypertension, diabetes and obesity models.
- BRFSS BMI is a whole number; the user's BMI is rounded the same way for those models.
- BRFSS column meanings follow the public codebook as commonly described and are **not verified** against the official 2015 codebook.
- `ever_smoked` in BRFSS means at least 100 cigarettes in a lifetime; the form's 'Used to smoke' and 'Smoke now' both map to yes.
- eGFR is calculated with CKD-EPI 2021 from creatinine, age and sex when not entered.
