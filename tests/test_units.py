import pytest

from src.data import units


@pytest.mark.parametrize(
    "quantity,unit,value,expected",
    [
        ("glucose", "mmol/L", 7.0, 126.112),
        ("creatinine", "umol/L", 88.4, 1.0),
        ("cholesterol", "mmol/L", 5.0, 193.35),
        ("height", "in", 70.0, 177.8),
        ("weight", "lb", 220.462, 100.0),
    ],
)
def test_conversions_and_round_trips(quantity, unit, value, expected):
    converted = units.convert(quantity, value, unit)
    assert converted == pytest.approx(expected, rel=1e-4)
    assert units.convert_back(quantity, converted, unit) == pytest.approx(value)


def test_unknown_unit_is_rejected():
    with pytest.raises(ValueError):
        units.convert("glucose", 5, "g/L")


# Reference values worked by hand from the published CKD-EPI 2021 equation. Checking them
# against an independent published calculator is listed in docs/OPEN_QUESTIONS.md.
@pytest.mark.parametrize(
    "creatinine,age,sex,expected",
    [
        (0.7, 50, "female", 105.3),  # at the female knot: 142 * 0.9938^50 * 1.012
        (0.9, 50, "male", 104.0),  # at the male knot: 142 * 0.9938^50
        (1.0, 50, "male", 91.7),
        (2.0, 70, "female", 26.4),
        (0.5, 30, "female", 129.2),
    ],
)
def test_egfr_ckd_epi_2021(creatinine, age, sex, expected):
    assert units.egfr_ckd_epi_2021(creatinine, age, sex) == pytest.approx(expected, abs=0.35)


def test_egfr_falls_with_age_and_creatinine():
    base = units.egfr_ckd_epi_2021(1.0, 40, "male")
    assert units.egfr_ckd_epi_2021(1.5, 40, "male") < base
    assert units.egfr_ckd_epi_2021(1.0, 70, "male") < base


@pytest.mark.parametrize(
    "age,midpoint", [(18, 21), (24.9, 21), (25, 27), (59, 57), (79, 77), (80, 82), (104, 82)]
)
def test_brfss_age_bands(age, midpoint):
    assert units.to_brfss_age(age) == midpoint


def test_bmi():
    assert units.bmi(170, 72.25) == pytest.approx(25.0)
