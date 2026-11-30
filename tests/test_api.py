import logging
import re

import pytest
from fastapi.testclient import TestClient

from src.api import auth as auth_module
from src.api.main import create_app
from src.api.settings import (
    CONSENT_VERSION,
    ConfigurationError,
    Settings,
    load_settings,
    validate,
)
from src.common import DISEASES, ROOT, config
from tests.conftest import LOCAL, headers, profile

PRIVATE = [
    ("get", "/me"), ("post", "/me/consent"), ("post", "/assess"), ("get", "/assessments"),
    ("post", "/whatif"), ("post", "/insights"),
    ("get", "/assessments/" + "a" * 32), ("delete", "/assessments/" + "a" * 32),
    ("get", "/assessments/" + "a" * 32 + "/changes"),
    ("get", "/me/prefill"), ("delete", "/me"),
]


def assess(client, name="high_blood_pressure", who="alice", **changes):
    return client.post("/assess", json=profile(name, **changes), headers=headers(who))


@pytest.mark.parametrize("method,path", PRIVATE)
@pytest.mark.parametrize("auth", [{}, {"Authorization": "Bearer nonsense"},
                                  {"Authorization": "Basic abc"}])
def test_private_endpoints_require_a_valid_token(client, method, path, auth):
    kwargs = {"json": {}} if method == "post" else {}
    assert getattr(client, method)(path, headers=auth, **kwargs).status_code == 401


def test_every_route_is_either_public_or_covered_above(client):
    public = {"/form-config", "/guidelines", "/health", "/docs", "/docs/oauth2-redirect",
              "/openapi.json"}
    template = {re.sub("a{32}", "{assessment_id}", p) for _, p in PRIVATE}
    paths = {r.path for r in client.app.routes}
    assert paths - public == template


@pytest.mark.parametrize("path", ["/form-config", "/guidelines", "/health"])
def test_public_endpoints(client, path):
    assert client.get(path).status_code == 200


def test_api_serves_under_vercel_prefix(assessor, repo, fake_auth):
    app = create_app(LOCAL, repo, fake_auth, assessor, root_path="/api")
    with TestClient(app) as prefixed:
        assert prefixed.get("/api/health").status_code == 200


@pytest.mark.parametrize(
    "method,path",
    [("get", "/health"), ("get", "/form-config"), ("get", "/me"), ("post", "/assess"),
     ("post", "/whatif")],
)
def test_responses_are_not_cached(client, method, path):
    kwargs = {"json": {}} if method == "post" else {}
    response = getattr(client, method)(path, **kwargs)
    assert response.headers["cache-control"] == "no-store"


def test_health_reports_paths(client):
    body = client.get("/health").json()
    assert set(body["scoring_paths"]) == set(DISEASES) and body["gemma_available"] is False


def test_assess_needs_consent(client):
    response = assess(client)
    assert response.status_code == 403 and response.json()["detail"] == "consent_required"
    client.post("/me/consent", json={"version": CONSENT_VERSION}, headers=headers())
    assert assess(client).status_code == 200


def test_old_consent_version_is_refused(client):
    response = client.post("/me/consent", json={"version": "old"}, headers=headers())
    assert response.status_code == 409


def test_happy_path(client, consented):
    body = assess(client).json()
    assert body["saved"] and body["id"]
    assert [r["disease"] for r in body["results"]] == list(DISEASES)
    assert body["overall_visit_level"] == "prompt"
    for result in body["results"]:
        assert result["scoring_path"] in (
            "blend", "lr_only", "lgbm_only", "none", "measured_bmi")
        if result["scoring_path"] == "measured_bmi":
            # Obesity judged from height and weight: a band, no model estimate or factors.
            assert result["disease"] == "obesity" and result["probability"] is None
            assert result["band"] in ("low", "medium", "high") and not result["factors"]
        elif result["status"] == "ok":
            assert result["band"] in ("low", "medium", "high") and result["factors"]
    assert body["disclaimer"] in body["report"]["text"]
    assert body["suggested_checks"]


def test_factors_only_use_entered_values(client, consented):
    body = profile("high_blood_pressure")
    body["inputs"].pop("glucose", None)
    result = client.post("/assess", json=body, headers=headers()).json()
    labels = " ".join(f["label"] for r in result["results"] for f in r["factors"])
    assert "cholesterol" not in labels and "glucose" not in labels


def test_partial_input_reports_not_enough_information(client, consented):
    body = assess(client, "missing_fields").json()
    for result in body["results"]:
        assert result["status"] == "insufficient_data" and result["missing_fields"]
        assert result["band"] is None
    assert body["overall_visit_level"] == "routine"


def test_treated_conditions_skip_their_model(client, consented):
    body = assess(client, "treated").json()
    by_name = {r["disease"]: r for r in body["results"]}
    for disease in ("hypertension", "diabetes"):
        assert by_name[disease]["status"] == "under_care"
        assert by_name[disease]["probability"] is None
        assert by_name[disease]["message"] == config("guidelines")["under_care_message"]
    assert by_name["ckd"]["status"] == "ok"
    assert "kidney_function" in [c["id"] for c in body["suggested_checks"]]


def test_units_are_converted(client, consented):
    body = assess(client, "mixed").json()
    assert body["inputs"]["glucose"] == pytest.approx(115.3, abs=0.1)


@pytest.mark.parametrize(
    "payload,field",
    [
        (profile("out_of_range"), "sbp"),
        ({"inputs": {"sex": "male"}}, "age"),
        ({"inputs": {"age": 40, "sex": "other"}}, "sex"),
        ({"inputs": {"age": 15, "sex": "male"}}, "age"),
        ({"inputs": {"age": "40", "sex": "male"}}, "age"),
        ({"inputs": {"age": 40, "sex": "male", "uid": "bob"}}, "uid"),
        ({"inputs": {"age": 40, "sex": "male", "sbp": 80, "dbp": 120}}, "dbp"),
        ({"inputs": {"age": 40, "sex": "male", "heavy_alcohol": "yes"}}, "heavy_alcohol"),
        ({"inputs": {"age": 40, "sex": "male"}, "units": {"glucose": "g/L"}}, "glucose"),
        ({"inputs": {"age": 40, "sex": "male"}, "acute_symptoms": ["hiccups"]}, "acute_symptoms"),
        ({"inputs": {"age": 40, "sex": "male"}, "user_id": "bob"}, "user_id"),
    ],
)
def test_invalid_input_gives_field_errors(client, consented, payload, field):
    response = client.post("/assess", json=payload, headers=headers())
    assert response.status_code == 422
    assert any(field in e["field"] for e in response.json()["errors"])
    assert consented.assessments == {}


def test_errors_do_not_echo_values(client, consented):
    payload = {"inputs": {"age": 40, "sex": "male", "sbp": 987.5}}
    assert "987.5" not in client.post("/assess", json=payload, headers=headers()).text


def test_acute_symptoms_bypass_the_models(client, consented, assessor, monkeypatch):
    def forbidden(*_, **__):
        raise AssertionError("models must not run for acute symptoms")

    monkeypatch.setattr(assessor, "assess", forbidden)
    monkeypatch.setattr("src.api.service.score_disease", forbidden)
    body = assess(client, "acute_symptoms").json()
    assert body["overall_visit_level"] == "emergency" and body["results"] == []
    assert {n["number"] for n in body["emergency"]["numbers"]} == {"112", "108"}
    assert body["saved"] and body["flags"]["urgent"] is True


def test_emergency_answer_even_with_bad_form_and_no_consent(client, repo):
    payload = {"acute_symptoms": ["fainting"], "inputs": {"age": 3, "junk": 1}}
    body = client.post("/assess", json=payload, headers=headers()).json()
    assert body["overall_visit_level"] == "emergency"
    assert body["saved"] is False and repo.assessments == {}


def test_emergency_tolerates_junk_and_repeats(client, consented):
    payload = {"acute_symptoms": [{"x": 1}, "chest_pain", "chest_pain", 7]}
    body = client.post("/assess", json=payload, headers=headers()).json()
    assert body["overall_visit_level"] == "emergency"
    assert sum("Chest pain" in r for r in body["overall_visit_reasons"]) == 1


def test_save_false_stores_nothing(client, consented):
    body = assess(client, save=False).json()
    assert body["saved"] is False and body["id"] is None
    assert consented.assessments == {}


def test_unverified_email_is_not_saved(client, consented):
    body = assess(client, who="unverified").json()
    assert body["not_saved_reason"] == "email_not_verified" and consented.assessments == {}


def test_record_round_trip_delete_and_snapshot(client, consented):
    created = assess(client).json()
    stored = client.get(f"/assessments/{created['id']}", headers=headers()).json()
    for key in ("inputs", "results", "overall_visit_level", "report", "model_bundle_version",
                "guideline_version", "suggested_checks", "flags"):
        assert stored[key] == created[key]
    assert not hasattr(consented, "update_assessment")
    assert client.delete(f"/assessments/{created['id']}", headers=headers()).status_code == 204
    assert client.get(f"/assessments/{created['id']}", headers=headers()).status_code == 404


def test_pagination_newest_first(client, consented):
    ids = [assess(client).json()["id"] for _ in range(5)]
    seen, cursor = [], None
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = client.get("/assessments", params=params, headers=headers()).json()
        seen += [i["id"] for i in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == ids[::-1]
    assert "inputs" not in page["items"][0]
    bad = client.get("/assessments", params={"cursor": "zzz"}, headers=headers())
    assert bad.status_code == 422


def test_prefill_returns_stable_fields_only(client, consented):
    assert client.get("/me/prefill", headers=headers()).json() == {"inputs": {}}
    assess(client)
    assess(client, "acute_symptoms")
    inputs = client.get("/me/prefill", headers=headers()).json()["inputs"]
    assert inputs["sex"] == "male" and inputs["height_cm"] == 170
    assert "age" not in inputs and "sbp" not in inputs


def test_users_cannot_reach_each_other(client, consented):
    alice = assess(client, who="alice").json()["id"]
    assert client.get(f"/assessments/{alice}", headers=headers("bob")).status_code == 404
    assert client.delete(f"/assessments/{alice}", headers=headers("bob")).status_code == 404
    assert client.get("/assessments", headers=headers("bob")).json()["items"] == []
    assert client.get("/me/prefill", headers=headers("bob")).json() == {"inputs": {}}
    page = client.get("/assessments", params={"limit": 1}, headers=headers("alice")).json()
    assert page["items"][0]["id"] == alice
    assert client.delete("/me", headers=headers("bob")).status_code == 204
    assert client.get(f"/assessments/{alice}", headers=headers("alice")).status_code == 200


def test_delete_account_removes_everything(client, consented, fake_auth):
    assess(client)
    assess(client)
    assert client.delete("/me", headers=headers()).status_code == 204
    assert "alice" not in consented.users and "alice" not in consented.assessments
    assert fake_auth.deleted == ["alice"]
    assert client.get("/assessments", headers=headers()).status_code == 401


def test_rate_limit(assessor, consented, fake_auth):
    settings = Settings(app_env="local", db_backend="memory", assess_rate_per_minute=2)
    with TestClient(create_app(settings, consented, fake_auth, assessor)) as client:
        codes = [assess(client).status_code for _ in range(3)]
        assert codes == [200, 200, 429]
        assert assess(client, who="bob").status_code == 200


def test_logs_hold_no_health_values(client, consented, caplog, assessor, monkeypatch):
    caplog.set_level(logging.DEBUG)
    body = profile("kidney_risk")
    body["inputs"].update(creatinine=7.31, weight_kg=63.7, sbp=173, dbp=101)
    saved = client.post("/assess", json=body, headers=headers()).json()["id"]
    client.get(f"/assessments/{saved}", headers=headers())
    client.post("/assess", json={"inputs": {"age": 40, "sex": "male", "sbp": 987.5}},
                headers=headers())

    def explode(*_):
        raise RuntimeError("secret value 173/101 creatinine 7.31")

    monkeypatch.setattr(assessor, "assess", explode)
    response = client.post("/assess", json=body, headers=headers())
    assert response.status_code == 500 and "7.31" not in response.text
    # Every server-side record from every library; only the test client's own lines are left out.
    ours = "\n".join(r.getMessage() for r in caplog.records if r.name != "httpx")
    assert "route=/assess" in ours and "unhandled=RuntimeError" in ours
    for secret in ("7.31", "63.7", "173", "987.5", "pedal", "creatinine", "alice", "token-",
                   saved):
        assert secret not in ours, f"{secret!r} appeared in the logs"


def test_sign_in_can_be_switched_off_locally(assessor, repo):
    settings = Settings(app_env="local", db_backend="memory", auth_enabled=False)
    app = create_app(settings, repo, None, assessor)
    with TestClient(app, client=("127.0.0.1", 50000)) as local:
        assert local.get("/form-config").json()["auth_enabled"] is False
        body = local.post("/assess", json=profile("high_blood_pressure")).json()
        assert body["saved"] is True
        assert local.get("/assessments").json()["items"][0]["id"] == body["id"]
    with TestClient(app, client=("192.168.1.20", 50000)) as other_machine:
        assert other_machine.get("/assessments").status_code == 403


def test_sign_in_is_on_unless_explicitly_off(client, monkeypatch):
    assert client.get("/form-config").json()["auth_enabled"] is True
    for value, expected in ((None, True), ("", True), ("no", True), ("0", True), ("False", False)):
        monkeypatch.setenv("APP_ENV", "local")
        if value is None:
            monkeypatch.delenv("AUTH_ENABLED", raising=False)
        else:
            monkeypatch.setenv("AUTH_ENABLED", value)
        assert load_settings().auth_enabled is expected


def test_vercel_url_supplies_production_frontend_origin(monkeypatch):
    monkeypatch.delenv("FRONTEND_ORIGIN", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("VERCEL_URL", "bioforge-preview.vercel.app")
    assert load_settings().frontend_origin == "https://bioforge-preview.vercel.app"


def test_firebase_service_account_can_be_loaded_from_environment(monkeypatch):
    expected_credential = object()
    initialized = {}

    def missing_app(_name):
        raise ValueError("not initialized")

    def initialize_app(credential, options, name):
        initialized.update(credential=credential, options=options, name=name)
        return object()

    monkeypatch.delenv("FIREBASE_AUTH_EMULATOR_HOST", raising=False)
    monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    monkeypatch.setenv("FIREBASE_SERVICE_ACCOUNT_JSON", '{"type":"service_account"}')
    monkeypatch.setattr(auth_module.firebase_admin, "get_app", missing_app)
    monkeypatch.setattr(
        auth_module.credentials, "Certificate", lambda data: expected_credential
    )
    monkeypatch.setattr(auth_module.firebase_admin, "initialize_app", initialize_app)

    auth_module.firebase_app("test-project")

    assert initialized["credential"] is expected_credential
    assert initialized["options"] == {"projectId": "test-project"}


def test_cors_only_for_the_frontend(client):
    ok = client.options("/assess", headers={
        "Origin": LOCAL.frontend_origin, "Access-Control-Request-Method": "POST"})
    assert ok.headers["access-control-allow-origin"] == LOCAL.frontend_origin
    bad = client.options("/assess", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


def test_production_requires_https(assessor, repo, fake_auth, monkeypatch):
    for name in ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(frontend_origin="https://app.example")
    app = create_app(settings, repo, fake_auth, assessor)
    with TestClient(app) as plain:
        assert plain.get("/health").status_code == 400
        assert plain.get("/docs").status_code in (400, 404)
    with TestClient(app, base_url="https://api.example") as secure:
        response = secure.get("/health")
        assert response.status_code == 200
        assert "strict-transport-security" in response.headers


@pytest.mark.parametrize(
    "settings,emulator",
    [
        (Settings(frontend_origin="https://a.example"), True),
        (Settings(frontend_origin="https://a.example", db_backend="memory"), False),
        (Settings(frontend_origin="*"), False),
        (Settings(frontend_origin="http://a.example"), False),
        (Settings(frontend_origin="https://a.example/path"), False),
        (Settings(frontend_origin="https://a.example,https://b.example"), False),
        (Settings(frontend_origin="https://a.example?next=/"), False),
        (Settings(frontend_origin="https://a.example", auth_enabled=False), False),
    ],
)
def test_unsafe_production_settings_are_refused(settings, emulator, monkeypatch):
    monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    monkeypatch.delenv("FIREBASE_AUTH_EMULATOR_HOST", raising=False)
    if emulator:
        monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", "127.0.0.1:9099")
    with pytest.raises(ConfigurationError):
        validate(settings)


def test_firestore_rules_deny_all_client_access():
    rules = (ROOT / "firebase" / "firestore.rules").read_text()
    assert re.findall(r"allow [^;]+;", rules) == ["allow read, write: if false;"]


def test_no_cost_or_price_code_and_no_committed_secrets():
    files = [*ROOT.glob("src/**/*.py"), *ROOT.glob("web/src/**/*.ts*"),
             *ROOT.glob("config/*.yaml"), *ROOT.glob("scripts/*.py")]
    for file in files:
        text = file.read_text(encoding="utf-8")
        assert not re.search(r"\b(price|prices|pricing|cost|costs|rupees)\b", text, re.I), file
        assert "BEGIN PRIVATE KEY" not in text and "AIza" not in text, file
    ignored = (ROOT / ".gitignore").read_text()
    for pattern in (".env", "serviceAccount", "data/raw/**"):
        assert pattern in ignored
