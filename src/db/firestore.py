"""Firestore implementation. Layout: users/{uid}/assessments/{assessment_id}."""

from __future__ import annotations

from google.cloud.firestore_v1 import Query

from src.db.repository import (
    ASSESSMENT_ID,
    Repository,
    check_uid,
    decode_cursor,
    encode_cursor,
    new_assessment_id,
    utc_now,
)

DELETE_BATCH = 200


class FirestoreRepository(Repository):
    def __init__(self, client):
        self.client = client

    def _user(self, uid: str):
        return self.client.collection("users").document(check_uid(uid))

    def _assessments(self, uid: str):
        return self._user(uid).collection("assessments")

    def get_user(self, uid):
        snapshot = self._user(uid).get()
        return snapshot.to_dict() if snapshot.exists else None

    def set_consent(self, uid, version, display_name):
        reference = self._user(uid)
        data = {"consent": {"version": version, "accepted_at": utc_now()}}
        if display_name:
            data["display_name"] = display_name
        if not reference.get().exists:
            data["created_at"] = utc_now()
        reference.set(data, merge=True)
        return reference.get().to_dict()

    def save_assessment(self, uid, record):
        assessment_id = new_assessment_id()
        # create() fails if the document exists, so a snapshot is never overwritten.
        self._assessments(uid).document(assessment_id).create(record)
        return assessment_id

    def list_assessments(self, uid, limit, cursor=None):
        collection = self._assessments(uid)
        query = collection.order_by("created_at", direction=Query.DESCENDING).order_by(
            "__name__", direction=Query.DESCENDING
        )
        if cursor:
            created_at, assessment_id = decode_cursor(cursor)
            query = query.start_after([created_at, collection.document(assessment_id)])
        documents = list(query.limit(limit + 1).stream())
        page = [{"id": d.id, **d.to_dict()} for d in documents[:limit]]
        more = len(documents) > limit
        next_cursor = encode_cursor(page[-1]["created_at"], page[-1]["id"]) if more else None
        return page, next_cursor

    def get_assessment(self, uid, assessment_id):
        if not ASSESSMENT_ID.match(assessment_id):
            return None
        snapshot = self._assessments(uid).document(assessment_id).get()
        return {"id": snapshot.id, **snapshot.to_dict()} if snapshot.exists else None

    def delete_assessment(self, uid, assessment_id):
        if not ASSESSMENT_ID.match(assessment_id):
            return False
        reference = self._assessments(uid).document(assessment_id)
        if not reference.get().exists:
            return False
        reference.delete()
        return True

    def delete_user(self, uid):
        while True:
            documents = list(self._assessments(uid).limit(DELETE_BATCH).stream())
            if not documents:
                break
            batch = self.client.batch()
            for document in documents:
                batch.delete(document.reference)
            batch.commit()
        self._user(uid).delete()
