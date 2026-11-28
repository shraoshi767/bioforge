import pytest

from src.common import config
from src.rules import engine
from src.rules.expressions import RuleError, evaluate

# rule id -> (values that fire it, values that must not)
CASES = {
    "HTN-CRIT-001": ({"sbp": 185, "dbp": 100}, {"sbp": 179, "dbp": 119}),
    "HTN-ABN-001": ({"sbp": 120, "dbp": 92}, {"sbp": 139, "dbp": 89}),
    "HTN-BORD-001": ({"sbp": 132, "dbp": 70}, {"sbp": 128, "dbp": 84}),
    "DM-CRIT-001": ({"glucose": 320}, {"glucose": 299}),
    "DM-CRIT-002": ({"glucose": 45}, {"glucose": 54}),
    "DM-LOW-001": ({"glucose": 60}, {"glucose": 70}),
    "DM-ABN-001": ({"glucose": 130, "glucose_type": "fasting"},
                   {"glucose": 130, "glucose_type": "random"}),
    "DM-ABN-002": ({"glucose": 210, "glucose_type": "random"},
                   {"glucose": 190, "glucose_type": "random"}),
    "DM-ABN-003": ({"hba1c": 6.6}, {"hba1c": 6.4}),
    "DM-BORD-001": ({"glucose": 110, "glucose_type": "fasting"},
                    {"glucose": 99, "glucose_type": "fasting"}),
    "DM-BORD-002": ({"glucose": 150}, {"glucose": 139}),
    "DM-BORD-003": ({"hba1c": 5.9}, {"hba1c": 5.6}),
    "CKD-ABN-001": ({"egfr": 45}, {"egfr": 60}),
    "CKD-ABN-002": ({"urine_protein": "2+"}, {"urine_protein": "negative"}),
    "CKD-BORD-001": ({"urine_protein": "trace"}, {"urine_protein": "negative"}),
    "OB-ABN-001": ({"bmi": 25.0}, {"bmi": 24.9}),
    "OB-BORD-001": ({"bmi": 23.5}, {"bmi": 22.9}),
    "OB-WAIST-001": ({"sex": "female", "waist_cm": 82}, {"sex": "male", "waist_cm": 82}),
}
INTERACTIONS = {
    "INT-KID-001": (({}, {"diabetes": "medium"}, set()), ({}, {"stroke": "high"}, set())),
    "INT-KID-002": (({}, {}, {"diabetes"}), ({}, {}, {"obesity"})),
}


def test_every_rule_has_a_case():
    cfg = config("guidelines")
    assert {r["id"] for r in cfg["rules"]} == set(CASES)
    assert {r["id"] for r in cfg["interactions"]} == set(INTERACTIONS)


@pytest.mark.parametrize("rule_id", CASES)
def test_rule_fires_and_does_not_fire(rule_id):
    positive, negative = CASES[rule_id]
    assert rule_id in engine.advise(positive, {}).fired_rules
    assert rule_id not in engine.advise(negative, {}).fired_rules


@pytest.mark.parametrize("rule_id", INTERACTIONS)
def test_interaction_rules(rule_id):
    positive, negative = INTERACTIONS[rule_id]
    fired = engine.advise(*positive)
    assert rule_id in fired.fired_rules
    assert "kidney_function" in [c["id"] for c in fired.suggested_checks]
    assert rule_id not in engine.advise(*negative).fired_rules


def test_no_values_and_low_bands_are_routine():
    advice = engine.advise({}, {d: "low" for d in config("guidelines")["band_checks"]})
    assert advice.level == "routine" and advice.suggested_checks == []
    assert advice.reasons == [config("guidelines")["routine_advice"]]


@pytest.mark.parametrize(
    "values,bands,expected",
    [
        ({}, {"stroke": "medium"}, "soon"),
        ({}, {"stroke": "high"}, "prompt"),
        ({}, {"stroke": "medium", "obesity": "medium"}, "prompt"),
        ({"sbp": 132, "dbp": 70}, {"diabetes": "high"}, "prompt"),
        ({"sbp": 190, "dbp": 100}, {"diabetes": "low"}, "emergency"),
        ({"hba1c": 5.9}, {"stroke": "low"}, "soon"),
        ({"hba1c": 7.0, "bmi": 23.5}, {}, "prompt"),
    ],
)
def test_level_is_the_maximum(values, bands, expected):
    assert engine.advise(values, bands).level == expected


def test_value_rules_work_without_any_model():
    advice = engine.advise({"sbp": 150, "dbp": 95}, {})
    assert advice.level == "prompt" and advice.suggested_checks


def test_every_check_and_rule_is_cited_and_flagged():
    cfg = config("guidelines")
    for item in [*cfg["rules"], *cfg["interactions"], *cfg["checks"].values()]:
        assert item["guideline"] and item["citation"] and isinstance(item["verified"], bool)
    advice = engine.advise({"sbp": 150, "dbp": 95}, {"diabetes": "high"})
    for check in advice.suggested_checks:
        assert set(check) >= {"name", "reason", "guideline", "citation", "verified"}
    assert "HTN-ABN-001" in advice.unverified_rules


def test_conditions_are_safe_and_typos_fail_loudly():
    assert evaluate("a > 1 or b > 1", {"a": None, "b": 2})
    assert not evaluate("a > 1 and b > 1", {"a": None, "b": 2})
    with pytest.raises(RuleError):
        evaluate("sbq > 1", {"sbp": 2})
    with pytest.raises(RuleError):
        evaluate("__import__('os').system('true') == 0", {})
