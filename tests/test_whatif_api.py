from copy import deepcopy
from datetime import UTC, datetime

import pytest

from src.common import DISEASES
from tests.conftest import headers, profile


def whatif(client, name="high_blood_pressure", changes=None, who="alice"):
    payload = profile(name)
    payload["changes"] = changes or {}
    return client.post("/whatif", json=payload, headers=headers(who))


def test_whatif_requires_auth_and_consent(client):
    payload = profile("high_blood_pressure")
    payload["changes"] = {}
    assert client.post("/whatif", json=payload).status_code == 401

    response = client.post("/whatif", json=payload, headers=headers())
    assert response.status_code == 403
    assert response.json()["detail"] == "consent_required"


def test_empty_changes_return_unchanged_scores(client, consented):
    response = whatif(client, name="obese")

    assert response.status_code == 200
    body = response.json()
    assert [condition["disease"] for condition in body["conditions"]] == list(DISEASES)
    for condition in body["conditions"]:
        assert condition["delta_points"] == 0
        assert condition["baseline"] == condition["simulated"]
    assert body["suggestions"]


@pytest.mark.parametrize(
    "name,changes,field",
    [
        ("high_blood_pressure", {"weight_kg": 50}, "weight_kg"),
        ("high_blood_pressure", {"unknown_field": True}, "unknown_field"),
        ("high_blood_pressure", {"physically_active": "yes"}, "physically_active"),
        ("healthy", {"smoking_status": "current"}, "smoking_status"),
    ],
)
def test_invalid_changes_return_field_errors(client, consented, name, changes, field):
    response = whatif(client, name=name, changes=changes)

    assert response.status_code == 422
    assert any(field in error["field"] for error in response.json()["errors"])


def test_whatif_does_not_save_or_call_gemma(client, consented, repo, assessor, monkeypatch):
    class RaisingGenerator:
        def generate(self, system, user):
            raise AssertionError("what-if must not call Gemma")

    def fail(*args, **kwargs):
        raise AssertionError("what-if must not explain scores")

    monkeypatch.setattr(assessor, "generator", RaisingGenerator())
    monkeypatch.setattr(assessor.explainer, "explain", fail)
    repo.save_assessment(
        "alice",
        {"created_at": datetime.now(UTC), "fixture": "existing assessment"},
    )
    before = deepcopy(repo.assessments)

    response = whatif(client)

    assert response.status_code == 200
    assert repo.assessments == before


def test_emergency_returns_without_simulation_or_saving(client, repo, assessor, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("emergency requests must not simulate")

    monkeypatch.setattr(assessor, "score_only", fail)
    response = client.post(
        "/whatif",
        json={"acute_symptoms": ["fainting"], "inputs": {"junk": 1}, "changes": "invalid"},
        headers=headers(),
    )

    assert response.status_code == 200
    assert response.json() == assessor.emergency(["fainting"], {})
    assert repo.assessments == {}


def test_under_care_and_insufficient_data_are_not_applicable(client, consented):
    treated = whatif(client, name="treated").json()
    treated_by_disease = {item["disease"]: item for item in treated["conditions"]}
    for disease in ("hypertension", "diabetes"):
        assert treated_by_disease[disease]["status"] == "not_applicable"

    missing = whatif(client, name="missing_fields").json()
    assert all(item["status"] == "not_applicable" for item in missing["conditions"])


def test_obesity_uses_measured_bmi_when_available(client, consented):
    body = whatif(client, name="healthy").json()

    obesity = next(condition for condition in body["conditions"]
                   if condition["disease"] == "obesity")

    assert obesity["kind"] == "measured_bmi"
    assert body["bmi"]["baseline"] is not None
    assert body["bmi"]["simulated"] == body["bmi"]["baseline"]


def test_changes_response_omits_suggestions(client, consented):
    body = whatif(client, changes={"physically_active": True}).json()

    assert "suggestions" not in body


def test_whatif_rate_limit_returns_429(client, consented):
    client.app.state.whatif_limiter.per_minute = 2

    assert whatif(client).status_code == 200
    assert whatif(client).status_code == 200
    limited = whatif(client)

    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "60"
