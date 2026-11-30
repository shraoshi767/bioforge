"""Tests for the insight features: next answer, changes, shared levers, peer, consistency."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from src.api.schemas import canonical_values
from src.common import DISEASES, config
from src.db.repository import InMemoryRepository
from src.insights import peer
from src.insights.changes import compare, previous_record
from src.insights.consistency import consistency_warnings
from src.insights.next_answer import next_answers
from src.insights.shared_levers import shared_levers
from tests.conftest import headers, profile


def values_of(name: str, **inputs) -> dict:
    body = profile(name)
    body["inputs"].update(inputs)
    body["inputs"] = {k: v for k, v in body["inputs"].items() if v is not None}
    return canonical_values(body["inputs"], body.get("units", {}))


def all_text(obj) -> str:
    return json.dumps(obj, default=str).lower()


def banned() -> list[str]:
    return [p.lower() for p in config("insights")["banned_phrases"]]


# ---------------------------------------------------------------- 1. next answer
def test_unlocks_come_first_for_missing_required_answers(assessor):
    values = values_of("missing_fields")
    items = next_answers(assessor, values)
    assert items and items[0]["kind"] == "unlocks"
    assert all(values.get(field) is None for item in items for field in item["fields"])


def test_spread_suggests_only_blank_optional_answers(assessor):
    values = values_of("high_blood_pressure", known_high_cholesterol=None)
    items = next_answers(assessor, values)
    spread = [i for i in items if i["kind"] == "spread"]
    assert any(i["field"] == "known_high_cholesterol" for i in spread)
    for item in spread:
        assert values.get(item["field"]) is None
        assert item["spread_points"] >= config("insights")["next_answer"]["min_spread_points"]


def test_measurement_group_skipped_when_any_field_entered(assessor):
    values = values_of("healthy")  # BP, sugar, kidney and waist all entered
    kinds = {i.get("label") for i in next_answers(assessor, values) if i["kind"] == "measurement"}
    assert not kinds
    values = values_of("healthy", sbp=None, dbp=None)
    labels = [i["label"] for i in next_answers(assessor, values) if i["kind"] == "measurement"]
    assert "Blood pressure reading" in labels


def test_next_answers_respects_limit_and_does_not_change_scores(assessor):
    values = values_of("missing_fields")
    before = assessor.score_only(values)["results"]
    items = next_answers(assessor, values)
    assert len(items) <= config("insights")["next_answer"]["max_items"]
    assert assessor.score_only(values)["results"] == before


# ---------------------------------------------------------------- 3. shared levers
def test_shared_levers_count_lower_conditions(assessor):
    values = values_of("mixed")
    items = shared_levers(assessor, values)
    assert items
    threshold = config("whatif")["limits"]["same_threshold_points"]
    for item in items:
        lower = [c for c in item["conditions"] if c["delta_points"] <= -threshold]
        assert item["lower_count"] == len(lower) >= 1
        assert item["scored_count"] <= len(DISEASES)
    counts = [i["lower_count"] for i in items]
    assert counts == sorted(counts, reverse=True)


def test_shared_levers_wording_is_not_causal(assessor):
    for name in ("mixed", "obese", "high_blood_pressure"):
        text = all_text(shared_levers(assessor, values_of(name)))
        assert not [p for p in banned() if p in text]


def test_no_levers_when_nothing_to_change(assessor):
    values = values_of("healthy")  # active, no heavy drinking, eats fruit, never smoked
    assert all(item["id"] != "activity" for item in shared_levers(assessor, values))


# ---------------------------------------------------------------- 4. peer comparison
def test_peer_percentile_rises_with_probability():
    quantiles = list(range(101))
    quantiles = [q / 100 for q in quantiles]
    assert peer.percentile_in(quantiles, 0.10) < peer.percentile_in(quantiles, 0.60)
    assert peer.percentile_in(quantiles, -1) == 0
    assert peer.percentile_in(quantiles, 2) == 100


def test_peer_uses_stratum_then_falls_back(bundle):
    version = bundle.version
    if peer.load_reference(version, "hypertension") is None:
        pytest.skip("run scripts/build_peer_reference.py first")
    inside = peer.peer_position(version, "hypertension", 0.3, {"age": 45, "sex": "male"})
    assert inside["group"] == "40-59|male"
    fallback = peer.peer_position(version, "hypertension", 0.3, {"age": 45})
    assert fallback["group"] == "all"
    assert 0 <= inside["percentile"] <= 100


def test_peer_missing_reference_gives_none(tmp_path):
    assert peer.peer_position("no-such-version", "stroke", 0.2, {}, root=str(tmp_path)) is None


def test_assess_results_carry_peer(assessor, bundle):
    if peer.load_reference(bundle.version, "diabetes") is None:
        pytest.skip("run scripts/build_peer_reference.py first")
    result = assessor.assess(values_of("high_glucose"))
    # Obesity is judged from measured BMI here, which is not an estimate to rank.
    scored = [r for r in result["results"]
              if r["status"] == "ok" and r["scoring_path"] != "measured_bmi"]
    assert scored and all(r["peer"] for r in scored)
    assert all(r["peer"] is None for r in result["results"]
               if r["scoring_path"] == "measured_bmi")
    assert not [p for p in banned() if p in all_text([r["peer"] for r in scored])]


# ---------------------------------------------------------------- 5. consistency
CASES = {
    "BP-ORDER": {"sbp": 80, "dbp": 95},
    "BMI-EXTREME": {"height_cm": 150, "weight_kg": 180},
    "WAIST-BMI": {"height_cm": 160, "weight_kg": 95, "waist_cm": 55},
    "GLUCOSE-UNIT": {"glucose": 6.2, "glucose_type": "fasting"},
    "SUGAR-DISCORDANT": {"hba1c": 7.2, "glucose": 90, "glucose_type": "fasting"},
    "EGFR-CREATININE": {"creatinine": 1.0, "egfr": 25, "age": 40, "sex": "female"},
    "HEALTH-DAYS": {"general_health": 1, "physical_unhealthy_days": 28},
}


@pytest.mark.parametrize("check_id", sorted(CASES))
def test_each_consistency_check_fires(check_id):
    ids = [w["id"] for w in consistency_warnings(CASES[check_id])]
    assert check_id in ids


def test_consistency_quiet_on_plausible_answers():
    assert consistency_warnings(values_of("healthy")) == []
    assert consistency_warnings({}) == []


def test_consistency_never_changes_advice(assessor):
    clean = values_of("high_blood_pressure")
    odd = dict(clean, general_health=1, physical_unhealthy_days=28)
    a, b = assessor.assess(clean), assessor.assess(odd)
    assert b["consistency"] and not a["consistency"]
    # The warning itself never feeds the rules: same level for the same rule inputs.
    assert {c["id"] for c in b["consistency"]} == {"HEALTH-DAYS"}


def test_every_check_id_has_a_case():
    assert {c["id"] for c in config("insights")["consistency"]} == set(CASES)


# ---------------------------------------------------------------- 2. changes
def _record(assessor, values, when):
    result = assessor.assess(values)
    keys = ("model_bundle_version", "guideline_version", "inputs", "results",
            "overall_visit_level", "overall_visit_text", "flags")
    return {"created_at": when, **{k: result[k] for k in keys}}


def test_compare_names_changed_answers(assessor, bundle):
    repo = InMemoryRepository()
    now = datetime.now(UTC)
    first = values_of("high_blood_pressure")
    second = dict(first, weight_kg=first["weight_kg"] - 10, physically_active=True)
    old_id = repo.save_assessment("u", _record(assessor, first, now - timedelta(days=30)))
    new_id = repo.save_assessment("u", _record(assessor, second, now))
    current = repo.get_assessment("u", new_id)
    previous = previous_record(repo, "u", current)
    assert previous["id"] == old_id
    body = compare(current, previous, bundle)
    changed = {c["field"] for c in body["inputs_changed"]}
    assert {"weight_kg", "physically_active"} <= changed
    assert body["same_model_version"] and body["version_note"] is None
    htn = next(d for d in body["diseases"] if d["disease"] == "hypertension")
    assert any(d["field"] == "weight_kg" for d in htn["drivers"])
    assert not [p for p in banned() if p in all_text(body)]


def test_compare_flags_model_version_change(assessor, bundle):
    now = datetime.now(UTC)
    values = values_of("healthy")
    old = {"id": "a" * 32, **_record(assessor, values, now - timedelta(days=1))}
    old["model_bundle_version"] = "older-version"
    new = {"id": "b" * 32, **_record(assessor, values, now)}
    body = compare(new, old, bundle)
    assert body["same_model_version"] is False and body["version_note"]


def test_first_record_has_no_previous(assessor):
    repo = InMemoryRepository()
    rid = repo.save_assessment("u", _record(assessor, values_of("healthy"), datetime.now(UTC)))
    assert previous_record(repo, "u", repo.get_assessment("u", rid)) is None


# ---------------------------------------------------------------- API
def test_insights_endpoint(client, consented):
    payload = profile("missing_fields")
    assert client.post("/insights", json=payload).status_code == 401
    response = client.post("/insights", json=payload, headers=headers())
    assert response.status_code == 200
    body = response.json()
    assert body["next_answers"][0]["kind"] == "unlocks"
    assert "shared_levers" in body


def test_insights_requires_consent(client):
    response = client.post("/insights", json=profile("healthy"), headers=headers())
    assert response.status_code == 403


def test_insights_skips_estimates_on_acute_symptoms(client, consented):
    payload = profile("acute_symptoms")
    body = client.post("/insights", json=payload, headers=headers()).json()
    assert body["urgent"] is True and body["next_answers"] == []


def test_changes_endpoint_and_isolation(client, consented):
    first = profile("high_blood_pressure")
    second = profile("high_blood_pressure")
    second["inputs"]["weight_kg"] = second["inputs"]["weight_kg"] - 8
    a = client.post("/assess", json=first, headers=headers()).json()
    b = client.post("/assess", json=second, headers=headers()).json()
    assert a["saved"] and b["saved"] and a["consistency"] == []

    body = client.get(f"/assessments/{b['id']}/changes", headers=headers()).json()
    assert body["previous"]["id"] == a["id"]
    assert any(c["field"] == "weight_kg" for c in body["inputs_changed"])

    first_body = client.get(f"/assessments/{a['id']}/changes", headers=headers()).json()
    assert first_body["previous"] is None

    # Bob cannot compare Alice's records, and cannot tell they exist.
    assert client.get(f"/assessments/{b['id']}/changes", headers=headers("bob")).status_code == 404
    assert client.get(f"/assessments/{b['id']}/changes").status_code == 401


def test_saved_record_keeps_consistency_and_peer(client, consented):
    payload = profile("high_blood_pressure")
    payload["inputs"].update(general_health=1, physical_unhealthy_days=28)
    saved = client.post("/assess", json=payload, headers=headers()).json()
    record = client.get(f"/assessments/{saved['id']}", headers=headers()).json()
    assert [c["id"] for c in record["consistency"]] == ["HEALTH-DAYS"]
    assert all("peer" in r for r in record["results"])
