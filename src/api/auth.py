"""Firebase ID token verification. The uid from the verified token is the only identity."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Protocol

import firebase_admin
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth, credentials
from google.auth.credentials import AnonymousCredentials

log = logging.getLogger("risk_advisor.auth")
bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class User:
    uid: str
    email_verified: bool


class AuthService(Protocol):
    def verify(self, token: str) -> User: ...

    def delete_account(self, uid: str) -> None: ...


class _EmulatorCredential(credentials.Base):
    def get_credential(self):
        return AnonymousCredentials()


def firebase_app(project_id: str) -> firebase_admin.App:
    name = f"risk-advisor-{project_id}"
    try:
        return firebase_admin.get_app(name)
    except ValueError:
        pass
    emulator = os.getenv("FIREBASE_AUTH_EMULATOR_HOST") or os.getenv("FIRESTORE_EMULATOR_HOST")
    service_account = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")
    # Real projects use GOOGLE_APPLICATION_CREDENTIALS or the platform's default credentials.
    if emulator:
        credential = _EmulatorCredential()
    elif service_account:
        credential = credentials.Certificate(json.loads(service_account))
    else:
        credential = credentials.ApplicationDefault()
    return firebase_admin.initialize_app(credential, {"projectId": project_id}, name=name)


class FirebaseAuthService:
    def __init__(self, app: firebase_admin.App):
        self.app = app

    def verify(self, token: str) -> User:
        claims = auth.verify_id_token(token, app=self.app, check_revoked=True)
        return User(claims["uid"], bool(claims.get("email_verified", False)))

    def delete_account(self, uid: str) -> None:
        try:
            auth.delete_user(uid, app=self.app)
        except auth.UserNotFoundError:
            pass


class DisabledAuthService:
    """Sign-in switched off for local development: everyone is one local user.

    Settings validation allows this only with APP_ENV=local, and requests are accepted only
    from this machine.
    """

    user = User("local-dev", True)

    def verify(self, token: str) -> User:
        return self.user

    def delete_account(self, uid: str) -> None:
        pass


LOOPBACK = ("127.0.0.1", "::1")


def current_user(
    request: Request, header: HTTPAuthorizationCredentials | None = Depends(bearer)
) -> User:
    service = request.app.state.auth
    if isinstance(service, DisabledAuthService):
        if request.client is None or request.client.host not in LOOPBACK:
            raise HTTPException(403, "With sign-in off, only this computer may connect.")
        return service.user
    unauthorised = HTTPException(
        401, "A valid sign-in is required.", headers={"WWW-Authenticate": "Bearer"}
    )
    if header is None or not header.credentials:
        raise unauthorised
    try:
        return service.verify(header.credentials)
    except Exception as error:
        log.info("token rejected: %s", type(error).__name__)
        raise unauthorised from None
