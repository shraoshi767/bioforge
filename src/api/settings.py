"""Environment settings. The defaults are the safe production ones."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlsplit

EMULATOR_VARIABLES = ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST")
CONSENT_VERSION = "2026-11-v1"


class ConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    app_env: str = "production"
    frontend_origin: str = "http://localhost:5173"
    project_id: str = "demo-risk-advisor"
    db_backend: str = "firestore"
    assess_rate_per_minute: int = 20
    auth_enabled: bool = True  # False switches sign-in off, for local development only

    @property
    def local(self) -> bool:
        return self.app_env == "local"


def load_settings() -> Settings:
    vercel_url = os.getenv("VERCEL_URL")
    settings = Settings(
        app_env=os.getenv("APP_ENV") or "production",
        frontend_origin=os.getenv("FRONTEND_ORIGIN")
        or (f"https://{vercel_url}" if vercel_url else "http://localhost:5173"),
        project_id=os.getenv("FIREBASE_PROJECT_ID") or "demo-risk-advisor",
        db_backend=os.getenv("DB_BACKEND") or "firestore",
        assess_rate_per_minute=int(os.getenv("ASSESS_RATE_PER_MINUTE") or 20),
        # Only the exact word "false" switches sign-in off.
        auth_enabled=(os.getenv("AUTH_ENABLED") or "true").strip().lower() != "false",
    )
    validate(settings)
    return settings


def validate(settings: Settings) -> None:
    """The auth emulator accepts unsigned tokens, so it must never run outside local mode."""
    if settings.local:
        return
    if not settings.auth_enabled:
        raise ConfigurationError("AUTH_ENABLED=false is only allowed when APP_ENV=local")
    present = [v for v in EMULATOR_VARIABLES if os.getenv(v)]
    if present:
        raise ConfigurationError(f"{present} may only be set when APP_ENV=local")
    if settings.db_backend == "memory":
        raise ConfigurationError("DB_BACKEND=memory is only allowed when APP_ENV=local")
    origin = settings.frontend_origin
    try:
        parsed_origin = urlsplit(origin)
        _ = parsed_origin.port
    except ValueError as error:
        raise ConfigurationError(
            "FRONTEND_ORIGIN must be one https origin outside local mode"
        ) from error
    if (
        parsed_origin.scheme != "https"
        or not parsed_origin.hostname
        or parsed_origin.username is not None
        or parsed_origin.password is not None
        or parsed_origin.path
        or parsed_origin.query
        or parsed_origin.fragment
        or any(character in origin for character in "*?,#")
        or any(character.isspace() for character in origin)
    ):
        raise ConfigurationError("FRONTEND_ORIGIN must be one https origin outside local mode")
