"""Unit conversions, BMI and the CKD-EPI 2021 race-free eGFR equation."""

from __future__ import annotations

GLUCOSE_MGDL_PER_MMOLL = 18.016
CHOLESTEROL_MGDL_PER_MMOLL = 38.67
CREATININE_UMOLL_PER_MGDL = 88.4
CM_PER_INCH = 2.54
KG_PER_POUND = 0.45359237

# unit name -> multiplier into the canonical unit of that quantity
FACTORS: dict[str, dict[str, float]] = {
    "glucose": {"mg/dL": 1.0, "mmol/L": GLUCOSE_MGDL_PER_MMOLL},
    "creatinine": {"mg/dL": 1.0, "umol/L": 1.0 / CREATININE_UMOLL_PER_MGDL},
    "cholesterol": {"mg/dL": 1.0, "mmol/L": CHOLESTEROL_MGDL_PER_MMOLL},
    "height": {"cm": 1.0, "in": CM_PER_INCH},
    "waist": {"cm": 1.0, "in": CM_PER_INCH},
    "weight": {"kg": 1.0, "lb": KG_PER_POUND},
}


def convert(quantity: str, value: float, unit: str) -> float:
    """Convert `value` from `unit` into the canonical unit. Unknown units raise ValueError."""
    try:
        return value * FACTORS[quantity][unit]
    except KeyError:
        raise ValueError(f"Unsupported unit {unit!r} for {quantity!r}") from None


def convert_back(quantity: str, value: float, unit: str) -> float:
    """Inverse of `convert`: canonical value into `unit`."""
    return value / convert(quantity, 1.0, unit)


def bmi(height_cm: float, weight_kg: float) -> float:
    if height_cm <= 0 or weight_kg <= 0:
        raise ValueError("height and weight must be positive")
    return weight_kg / (height_cm / 100.0) ** 2


# NHANES public files record every age of 80 or more as 80.
NHANES_AGE_TOP_CODE = 80


def egfr_ckd_epi_2021(creatinine_mgdl: float, age_years: float, sex: str) -> float:
    """CKD-EPI creatinine equation 2021 (Inker et al., N Engl J Med 2021), mL/min/1.73 m2."""
    if creatinine_mgdl <= 0 or age_years <= 0:
        raise ValueError("creatinine and age must be positive")
    if sex not in ("female", "male"):
        raise ValueError("sex must be 'female' or 'male'")
    female = sex == "female"
    kappa = 0.7 if female else 0.9
    alpha = -0.241 if female else -0.302
    ratio = creatinine_mgdl / kappa
    value = 142.0 * min(ratio, 1.0) ** alpha * max(ratio, 1.0) ** -1.200 * 0.9938**age_years
    return value * 1.012 if female else value


# BRFSS 5-year age bands (codes 1..13). The model sees the band midpoint.
BRFSS_AGE_BANDS = [
    (18, 24), (25, 29), (30, 34), (35, 39), (40, 44), (45, 49), (50, 54),
    (55, 59), (60, 64), (65, 69), (70, 74), (75, 79), (80, 200),
]
BRFSS_AGE_MIDPOINTS = [21.0, 27.0, 32.0, 37.0, 42.0, 47.0, 52.0, 57.0, 62.0, 67.0, 72.0, 77.0, 82.0]


def to_brfss_age(age_years: float) -> float:
    for (_, high), midpoint in zip(BRFSS_AGE_BANDS, BRFSS_AGE_MIDPOINTS, strict=True):
        if age_years < high + 1:
            return midpoint
    return BRFSS_AGE_MIDPOINTS[-1]
