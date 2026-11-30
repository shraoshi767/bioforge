from copy import deepcopy

from src.api.service import apply_changes
from src.api.whatif import build_response
from src.common import config
from tests.conftest import profile


def test_score_only_matches_assessment(assessor):
    values = profile("high_blood_pressure")["inputs"]
    assessed = assessor.assess(values)
    scored = assessor.score_only(values)

    by_disease = {result["disease"]: result for result in scored["results"]}
    for result in assessed["results"]:
        actual = by_disease[result["disease"]]
        assert actual["status"] == result["status"]
        assert actual["band"] == result["band"]
        assert actual["probability"] == result["probability"]
        assert actual["scoring_path"] == result["scoring_path"]
        item = assessor.bundle.diseases.get(result["disease"])
        assert actual["columns"] == (item.settings["columns"] if item else [])


def test_score_only_handles_under_care_without_scoring(assessor):
    values = profile(
        "high_blood_pressure",
        inputs={"diagnosed_conditions": ["hypertension"]},
    )["inputs"]

    result = next(
        item for item in assessor.score_only(values)["results"]
        if item["disease"] == "hypertension"
    )

    assert result["status"] == "under_care"
    assert result["band"] is None
    assert result["probability"] is None
    assert result["scoring_path"] == "none"


def test_empty_changes_preserve_scores_and_inputs(assessor):
    values = profile("high_blood_pressure")["inputs"]
    original = deepcopy(values)

    unchanged = apply_changes(values, {})

    assert unchanged == values
    assert unchanged is not values
    assert values == original
    assert assessor.score_only(unchanged)["results"] == assessor.score_only(values)["results"]

    changed = apply_changes(values, {"weight_kg": 72})
    assert changed["weight_kg"] == 72
    assert values == original


def test_score_only_does_not_call_explainer_or_report_generator(assessor, monkeypatch):
    class RaisingGenerator:
        def generate(self, system, user):
            raise AssertionError("score_only must not generate a report")

    def fail(*args, **kwargs):
        raise AssertionError("score_only must not explain scores")

    monkeypatch.setattr(assessor, "generator", RaisingGenerator())
    monkeypatch.setattr(assessor.explainer, "explain", fail)

    assessor.score_only(profile("high_blood_pressure")["inputs"])


def test_healthy_profile_has_no_inappropriate_suggestions(assessor):
    response = build_response(assessor, profile("healthy")["inputs"], {})

    assert response["suggestions"] == []


def test_high_risk_suggestions_are_ranked_capped_and_safe(assessor):
    values = profile("obese")["inputs"]
    response = build_response(assessor, values, {})
    suggestions = response["suggestions"]

    assert suggestions
    assert len(suggestions) <= config("whatif")["limits"]["max_suggestions"]
    assert [abs(item["delta_points"]) for item in suggestions] == sorted(
        (abs(item["delta_points"]) for item in suggestions), reverse=True
    )
    banned_phrases = [phrase.casefold() for phrase in config("whatif")["banned_phrases"]]
    for suggestion in suggestions:
        assert suggestion["change"]["field"]
        assert suggestion["condition"] in {
            condition["disease"] for condition in response["conditions"]
        }
        assert not any(
            phrase in suggestion["sentence"].casefold() for phrase in banned_phrases
        )
        if suggestion["id"] == "weight":
            height = values["height_cm"] / 100
            weight_lever = next(
                item for item in config("whatif")["levers"] if item["id"] == "weight"
            )
            assert suggestion["change"]["value"] / height**2 >= \
                weight_lever["limits"]["bmi_floor"]
        if suggestion["id"] == "smoking":
            assert values["smoking_status"] == "current"
            assert suggestion["change"]["value"] == "former"
