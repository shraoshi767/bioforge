"""Real Firebase Auth verification and Firestore storage against the Emulator Suite.

Run with: scripts/test_emulator.sh
"""

import base64
import json
import os
import time
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from src.api.auth import FirebaseAuthService, firebase_app
from src.api.main import create_app
from src.api.settings import CONSENT_VERSION, Settings
from tests.conftest import profile

AUTH = os.getenv("FIREBASE_AUTH_EMULATOR_HOST")
STORE = os.getenv("FIRESTORE_EMULATOR_HOST")
PROJECT = "demo-risk-advisor"

pytestmark = [
    pytest.mark.emulator,
    pytest.mark.skipif(not (AUTH and STORE), reason="Firebase emulators are not running"),
]


def identity(method: str, body: dict) -> dict:
    url = f"http://{AUTH}/identitytoolkit.googleapis.com/v1/accounts:{method}?key=demo"
    response = httpx.post(url, json=body, timeout=20)
    response.raise_for_status()
    return response.json()


class Person:
    def __init__(self, verify: bool = True):
        self.email = f"{uuid.uuid4().hex[:10]}@example.test"
        self.password = "test-password-123"
        created = identity("signUp", {
            "email": self.email, "password": self.password, "returnSecureToken": True})
        self.uid, self.token = created["localId"], created["idToken"]
        if verify:
            identity("sendOobCode", {"requestType": "VERIFY_EMAIL", "idToken": self.token})
            codes = httpx.get(f"http://{AUTH}/emulator/v1/projects/{PROJECT}/oobCodes").json()
            code = next(c["oobCode"] for c in reversed(codes["oobCodes"])
                        if c["email"] == self.email)
            identity("update", {"oobCode": code})
            self.token = identity("signInWithPassword", {
                "email": self.email, "password": self.password, "returnSecureToken": True,
            })["idToken"]

    @property
    def headers(self):
        return {"Authorization": f"Bearer {self.token}"}


@pytest.fixture(scope="module")
def client(assessor):
    settings = Settings(app_env="local", project_id=PROJECT, assess_rate_per_minute=1000)
    from firebase_admin import firestore

    from src.db.firestore import FirestoreRepository

    app = firebase_app(PROJECT)
    repository = FirestoreRepository(firestore.client(app))
    api = create_app(settings, repository, FirebaseAuthService(app), assessor)
    with TestClient(api) as test_client:
        yield test_client


def consent(client, person):
    response = client.post(
        "/me/consent", json={"version": CONSENT_VERSION}, headers=person.headers)
    assert response.status_code == 200


def segment(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def forged_token(uid: str, expires_in: int, project: str = PROJECT) -> str:
    now = int(time.time())
    claims = {
        "iss": f"https://securetoken.google.com/{project}", "aud": project, "sub": uid,
        "user_id": uid, "iat": now - 7200, "auth_time": now - 7200, "exp": now + expires_in,
    }
    return f"{segment({'alg': 'none', 'typ': 'JWT'})}.{segment(claims)}."


def test_no_token_invalid_and_expired_are_401(client):
    person = Person()
    protected = [
        ("get", "/me"),
        ("post", "/assess"),
        ("get", "/assessments"),
        ("get", "/me/prefill"),
    ]
    invalid_tokens = (
        "garbage",
        forged_token(person.uid, -3600),
        forged_token(person.uid, 3600, project="another-project"),
        forged_token("no-such-user", 3600),
    )
    for method, path in protected:
        kwargs = {"json": {}} if method == "post" else {}
        assert getattr(client, method)(path, **kwargs).status_code == 401
        for token in invalid_tokens:
            response = getattr(client, method)(
                path, headers={"Authorization": f"Bearer {token}"}, **kwargs)
            assert response.status_code == 401


def test_verified_token_works_and_email_flag_is_read(client):
    verified, unverified = Person(), Person(verify=False)
    assert client.get("/me", headers=verified.headers).json()["email_verified"] is True
    assert client.get("/me", headers=unverified.headers).json()["email_verified"] is False


def test_firestore_round_trip_pagination_and_delete(client):
    person = Person()
    consent(client, person)
    ids = [
        client.post("/assess", json=profile("high_blood_pressure"), headers=person.headers)
        .json()["id"] for _ in range(3)
    ]
    assert all(ids)
    first = client.get("/assessments", params={"limit": 2}, headers=person.headers).json()
    second = client.get("/assessments", params={"limit": 2, "cursor": first["next_cursor"]},
                        headers=person.headers).json()
    assert [i["id"] for i in first["items"] + second["items"]] == ids[::-1]
    assert second["next_cursor"] is None
    record = client.get(f"/assessments/{ids[0]}", headers=person.headers).json()
    assert record["inputs"]["sbp"] == 158 and record["model_bundle_version"]
    assert client.delete(f"/assessments/{ids[0]}", headers=person.headers).status_code == 204
    assert client.get(f"/assessments/{ids[0]}", headers=person.headers).status_code == 404


def test_isolation_between_two_real_users(client):
    alice, bob = Person(), Person()
    consent(client, alice)
    consent(client, bob)
    secret = client.post("/assess", json=profile("mixed"), headers=alice.headers).json()["id"]
    assert client.get(f"/assessments/{secret}", headers=bob.headers).status_code == 404
    assert client.delete(f"/assessments/{secret}", headers=bob.headers).status_code == 404
    assert client.get("/assessments", headers=bob.headers).json()["items"] == []
    assert client.delete("/me", headers=bob.headers).status_code == 204
    assert client.get(f"/assessments/{secret}", headers=alice.headers).status_code == 200


def test_delete_account_removes_data_and_auth_user(client):
    person = Person()
    consent(client, person)
    client.post("/assess", json=profile("healthy"), headers=person.headers)
    assert client.delete("/me", headers=person.headers).status_code == 204
    repository = client.app.state.repo
    assert repository.get_user(person.uid) is None
    assert repository.list_assessments(person.uid, 10) == ([], None)
    assert client.get("/me", headers=person.headers).status_code == 401
    gone = httpx.post(
        f"http://{AUTH}/identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=demo",
        json={"email": person.email, "password": person.password})
    assert gone.status_code == 400


def test_security_rules_deny_direct_client_access(client):
    person = Person()
    consent(client, person)
    saved = client.post("/assess", json=profile("healthy"), headers=person.headers).json()["id"]
    base = f"http://{STORE}/v1/projects/{PROJECT}/databases/(default)/documents"
    own = f"{base}/users/{person.uid}/assessments/{saved}"
    # Even the owner, signed in, cannot use the database directly.
    assert httpx.get(own, headers=person.headers).status_code == 403
    assert httpx.delete(own, headers=person.headers).status_code == 403
    assert httpx.get(f"{base}/users/{person.uid}").status_code == 403
    write = httpx.patch(f"{base}/users/{person.uid}", headers=person.headers,
                        json={"fields": {"x": {"stringValue": "y"}}})
    assert write.status_code == 403
    assert client.get(f"/assessments/{saved}", headers=person.headers).status_code == 200
