"""Storage interface. Every method takes the verified uid and stays inside that user's data.

Assessments are immutable snapshots: there is deliberately no update method.
"""

from __future__ import annotations

import base64
import binascii
import copy
import re
import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime

ASSESSMENT_ID = re.compile(r"^[a-f0-9]{32}$")


class InvalidCursorError(ValueError):
    pass


def new_assessment_id() -> str:
    return uuid.uuid4().hex


def utc_now() -> datetime:
    return datetime.now(UTC)


def encode_cursor(created_at: datetime, assessment_id: str) -> str:
    raw = f"{created_at.isoformat()}|{assessment_id}".encode()
    return base64.urlsafe_b64encode(raw).decode()


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        stamp, assessment_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        created_at = datetime.fromisoformat(stamp)
    except (ValueError, binascii.Error, UnicodeDecodeError) as error:
        raise InvalidCursorError("invalid cursor") from error
    if not ASSESSMENT_ID.match(assessment_id) or created_at.tzinfo is None:
        raise InvalidCursorError("invalid cursor")
    return created_at, assessment_id


def check_uid(uid: str) -> str:
    if not uid or "/" in uid or uid in (".", ".."):
        raise ValueError("invalid uid")
    return uid


class Repository(ABC):
    @abstractmethod
    def get_user(self, uid: str) -> dict | None: ...

    @abstractmethod
    def set_consent(self, uid: str, version: str, display_name: str | None) -> dict: ...

    @abstractmethod
    def save_assessment(self, uid: str, record: dict) -> str:
        """record must contain created_at (aware datetime). Returns the new id."""

    @abstractmethod
    def list_assessments(
        self, uid: str, limit: int, cursor: str | None = None
    ) -> tuple[list[dict], str | None]:
        """Newest first. Each item includes its id."""

    @abstractmethod
    def get_assessment(self, uid: str, assessment_id: str) -> dict | None: ...

    @abstractmethod
    def delete_assessment(self, uid: str, assessment_id: str) -> bool: ...

    @abstractmethod
    def delete_user(self, uid: str) -> None:
        """Remove the user document and every assessment."""


class InMemoryRepository(Repository):
    """For tests and for running without a database. Data is lost on restart."""

    def __init__(self):
        self.users: dict[str, dict] = {}
        self.assessments: dict[str, dict[str, dict]] = {}

    def get_user(self, uid):
        return copy.deepcopy(self.users.get(check_uid(uid)))

    def set_consent(self, uid, version, display_name):
        user = self.users.setdefault(check_uid(uid), {"created_at": utc_now()})
        user["consent"] = {"version": version, "accepted_at": utc_now()}
        if display_name:
            user["display_name"] = display_name
        return copy.deepcopy(user)

    def save_assessment(self, uid, record):
        assessment_id = new_assessment_id()
        self.assessments.setdefault(check_uid(uid), {})[assessment_id] = copy.deepcopy(record)
        return assessment_id

    def list_assessments(self, uid, limit, cursor=None):
        items = sorted(
            self.assessments.get(check_uid(uid), {}).items(),
            key=lambda kv: (kv[1]["created_at"], kv[0]), reverse=True,
        )
        if cursor:
            after = decode_cursor(cursor)
            items = [kv for kv in items if (kv[1]["created_at"], kv[0]) < after]
        page = [{"id": k, **copy.deepcopy(v)} for k, v in items[:limit]]
        more = len(items) > limit
        next_cursor = encode_cursor(page[-1]["created_at"], page[-1]["id"]) if more else None
        return page, next_cursor

    def get_assessment(self, uid, assessment_id):
        record = self.assessments.get(check_uid(uid), {}).get(assessment_id)
        return {"id": assessment_id, **copy.deepcopy(record)} if record else None

    def delete_assessment(self, uid, assessment_id):
        return self.assessments.get(check_uid(uid), {}).pop(assessment_id, None) is not None

    def delete_user(self, uid):
        self.assessments.pop(check_uid(uid), None)
        self.users.pop(uid, None)
