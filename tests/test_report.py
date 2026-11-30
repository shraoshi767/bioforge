import pytest

from src.api.schemas import canonical_values
from src.report import template
from src.report.checker import check_report
from src.report.gemma import write_report
from tests.conftest import profile

DATA = {
    "disclaimer": "This tool estimates risk and suggests when to see a doctor. It is not a "
    "diagnosis and does not replace a doctor. Please discuss these results with a qualified "
    "healthcare professional.",
    "overall_visit_level": "prompt",
    "overall_visit_text": "See a doctor within about a week",
    "overall_visit_reasons": ["Your profile shows a higher estimated risk of hypertension, based "
                              "on patterns in the data."],
    "diseases": [
        {"name": "Hypertension", "band": "high", "status": "ok", "status_line": "Band: High",
         "message": None, "factors": [{"label": "age 52", "direction": "raises"}],
         "scoring_path": "blend", "prototype_only": False, "population_caveat": True},
        {"name": "Diabetes", "band": None, "status": "insufficient_data",
         "status_line": "Status: Not enough information",
         "message": "Not enough information to estimate this risk.", "factors": [],
         "scoring_path": "none", "prototype_only": False, "population_caveat": True},
    ],
    "suggested_checks": [
        {"name": "Blood pressure confirmation", "reason": "A repeat measurement confirms it.",
         "guideline": "Indian Guidelines on Hypertension-IV (2019)", "citation": "J Hum Hypertens.",
         "verified": False}],
    "notes": ["These results are estimates."],
}
GOOD = template.render(DATA)


def test_faithful_report_passes():
    assert check_report(GOOD, DATA) == []


@pytest.mark.parametrize(
    "old,new",
    [
        ("## Suggested checks", "## Suggested checks\n\n- **Brain MRI**: look inside."),
        ("age 52", "age 52; an abnormal ECG"),
        ("age 52", "age 61"),
        ("Band: High", "Band: High\n\nRecheck in 3 weeks."),
        ("Band: High", "Band: High\n\nRecheck in two weeks."),
        ("These results are estimates.", "These results follow the KDIGO guideline."),
        ("Indian Guidelines on Hypertension-IV (2019)", "European Society guideline"),
        ("Band: High", "Band: Low"),
        ("Band: High", "Band: High\n\nThis is a low risk result."),
        ("**See a doctor within about a week**", "**No urgent need**"),
        ("These results are estimates.", "You have hypertension."),
        ("These results are estimates.", "You will develop a stroke."),
        ("These results are estimates.", "Ask about starting amlodipine."),
        ("## Diabetes", "## Cancer"),
        (DATA["disclaimer"], ""),
        ("Factors that pushed this estimate up: age 52.", ""),
        ("Factors that pushed this estimate up: age 52.", "Factors: age 52 lowered it."),
    ],
)
def test_invented_content_fails(old, new):
    assert old in GOOD
    assert check_report(GOOD.replace(old, new, 1), DATA), f"accepted: {new!r}"


class Scripted:
    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def available(self):
        return True

    def generate(self, system, user):
        self.prompts.append(system)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_good_model_text_is_used():
    result = write_report(DATA, Scripted(GOOD))
    assert result["generator"] == "gemma" and result["attempts"] == 1


def test_one_stricter_retry_then_success():
    generator = Scripted(GOOD.replace("age 52", "age 70"), GOOD)
    result = write_report(DATA, generator)
    assert result["generator"] == "gemma" and result["attempts"] == 2
    assert "broke a rule" in generator.prompts[1]


def test_two_failures_use_the_template():
    result = write_report(DATA, Scripted("You have it.", "Still wrong."))
    assert result["generator"] == "template" and check_report(result["text"], DATA) == []


def test_generator_error_uses_the_template():
    assert write_report(DATA, Scripted(TimeoutError()))["generator"] == "template"


@pytest.mark.parametrize(
    "name",
    ["healthy", "high_blood_pressure", "high_glucose", "obese", "kidney_risk", "mixed",
     "treated", "missing_fields"],
)
def test_template_reports_pass_the_checker_with_gemma_disabled(assessor, name, monkeypatch):
    seen = {}
    import src.api.service as service

    def capture(data, generator):
        seen["data"] = data
        return write_report(data, generator)

    monkeypatch.setattr(service, "write_report", capture)
    body = profile(name)
    result = assessor.assess(canonical_values(body["inputs"], body.get("units", {})))
    assert result["report"]["generator"] == "template"
    assert check_report(result["report"]["text"], seen["data"]) == []


def test_cards_do_not_let_a_band_contradict_entered_values(assessor):
    def results(name):
        body = profile(name)
        out = assessor.assess(canonical_values(body["inputs"], body.get("units", {})))
        return {r["disease"]: r for r in out["results"]}

    assert "outside the usual range" in results("high_blood_pressure")["hypertension"]["message"]
    glucose = results("high_glucose")
    assert "outside the usual range" in glucose["diabetes"]["message"]
    assert glucose["hypertension"]["message"] is None
    assert "measured BMI is 20.8" in results("healthy")["obesity"]["message"]


def test_emergency_report(assessor):
    result = assessor.emergency(["chest_pain"], {})
    assert result["overall_visit_level"] == "emergency" and result["results"] == []
    assert "112" in result["report"]["text"]


@pytest.mark.parametrize("weight,band", [(56, "low"), (64, "medium"), (80, "high")])
def test_obesity_is_judged_from_measured_bmi(assessor, weight, band):
    body = profile("healthy", inputs={**profile("healthy")["inputs"], "weight_kg": weight})
    out = assessor.assess(canonical_values(body["inputs"], body.get("units", {})))
    obesity = next(r for r in out["results"] if r["disease"] == "obesity")

    assert obesity["scoring_path"] == "measured_bmi"
    assert obesity["band"] == band
    assert obesity["probability"] is None and obesity["factors"] == []
    assert not obesity["prototype_only"]
    # The visit reasons come from the BMI rules, never from an "estimated risk of obesity".
    assert not any("estimated risk of obesity" in r for r in out["overall_visit_reasons"])
