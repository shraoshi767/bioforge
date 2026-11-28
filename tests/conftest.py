from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from src.api.auth import User
from src.api.main import create_app
from src.api.service import Assessor
from src.api.settings import CONSENT_VERSION, Settings
from src.common import PROCESSED_DIR, ROOT, read_yaml
from src.db.repository import InMemoryRepository
from src.models.bundle import latest_version, load_bundle

PROFILES = read_yaml(ROOT / "tests" / "fixtures" / "profiles.yaml")
LOCAL = Settings(app_env="local", db_backend="memory", assess_rate_per_minute=1000)


def profile(name: str, **changes) -> dict:
    body = copy.deepcopy(PROFILES[name])
    body.update(changes)
    return body


def need_data():
    if not (PROCESSED_DIR / "ckd" / "split_ids.json").exists():
        pytest.skip("run scripts/build_dataset.py first")


@pytest.fixture(scope="session")
def bundle():
    if latest_version() is None:
        pytest.skip("run scripts/train.py first")
    loaded = load_bundle()
    assert not [e for d in loaded.diseases.values() for e in d.errors]
    return loaded


@pytest.fixture(scope="session")
def assessor(bundle):
    return Assessor(bundle, generator=None)


class FakeAuth:
    """Stands in for Firebase in unit tests. The emulator tests use the real service."""

    def __init__(self):
        self.users = {
            "token-alice": User("alice", True),
            "token-bob": User("bob", True),
            "token-unverified": User("carol", False),
        }
        self.deleted: list[str] = []

    def verify(self, token: str) -> User:
        user = self.users.get(token)
        if user is None or user.uid in self.deleted:
            raise ValueError("bad token")
        return user

    def delete_account(self, uid: str) -> None:
        self.deleted.append(uid)


@pytest.fixture
def repo():
    return InMemoryRepository()


@pytest.fixture
def fake_auth():
    return FakeAuth()


@pytest.fixture
def client(assessor, repo, fake_auth):
    app = create_app(LOCAL, repo, fake_auth, assessor)
    with TestClient(app) as test_client:
        yield test_client


def headers(who: str = "alice") -> dict:
    return {"Authorization": f"Bearer token-{who}"}


@pytest.fixture
def consented(repo):
    for uid in ("alice", "bob", "carol"):
        repo.set_consent(uid, CONSENT_VERSION, None)
    return repo
