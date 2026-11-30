"""FastAPI application (spec 16). Logs carry request ids, status codes and timings only."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import deque

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError

from src.api.auth import (
    AuthService,
    DisabledAuthService,
    FirebaseAuthService,
    User,
    current_user,
    firebase_app,
)
from src.api.schemas import (
    FieldError,
    canonical_values,
    insights_request_model,
    request_model,
    whatif_request_model,
)
from src.api.service import Assessor
from src.api.settings import CONSENT_VERSION, Settings, load_settings, validate
from src.api.whatif import build_response as build_whatif_response
from src.api.whatif import validate_changes as validate_whatif_changes
from src.common import config, seed_everything
from src.db.repository import (
    ASSESSMENT_ID,
    InMemoryRepository,
    InvalidCursorError,
    Repository,
    utc_now,
)
from src.insights.changes import compare as compare_records
from src.insights.changes import previous_record
from src.insights.next_answer import next_answers
from src.insights.shared_levers import shared_levers
from src.models.bundle import load_bundle
from src.report.gemma import generator_from_env

log = logging.getLogger("risk_advisor.api")
PREFILL_FIELDS = (
    "sex", "height_cm", "known_heart_disease", "diagnosed_conditions", "treated_conditions",
)
RECORD_KEYS = (
    "model_bundle_version", "guideline_version", "inputs", "results", "overall_visit_level",
    "overall_visit_text", "overall_visit_reasons", "suggested_checks", "notes", "report",
    "disclaimer", "emergency", "flags", "consistency",
)


class ConsentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: StrictStr
    display_name: StrictStr | None = Field(default=None, max_length=80)


class RateLimiter:
    """Sliding one-minute window per user, held in this process."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.hits: dict[str, deque] = {}
        self.lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self.lock:
            window = self.hits.setdefault(key, deque())
            while window and now - window[0] > 60:
                window.popleft()
            if len(window) >= self.per_minute:
                return False
            window.append(now)
            return True


def _repository(settings: Settings) -> Repository:
    if settings.db_backend == "memory":
        return InMemoryRepository()
    from firebase_admin import firestore

    from src.db.firestore import FirestoreRepository

    return FirestoreRepository(firestore.client(firebase_app(settings.project_id)))


def create_app(
    settings: Settings | None = None,
    repository: Repository | None = None,
    auth_service: AuthService | None = None,
    assessor: Assessor | None = None,
    root_path: str = "",
) -> FastAPI:
    seed_everything()
    settings = settings or load_settings()
    validate(settings)
    app = FastAPI(
        title="Disease risk and doctor-visit advisor",
        docs_url="/docs" if settings.local else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.local else None,
    )
    app.root_path = root_path
    app.state.settings = settings
    app.state.repo = repository or _repository(settings)
    if not settings.auth_enabled:
        log.warning("sign-in is switched off (local development)")
        auth_service = DisabledAuthService()
    app.state.auth = auth_service or FirebaseAuthService(firebase_app(settings.project_id))
    app.state.assessor = assessor or Assessor(load_bundle(), generator_from_env())
    app.state.limiter = RateLimiter(settings.assess_rate_per_minute)
    app.state.whatif_limiter = RateLimiter(
        config("whatif")["limits"]["rate_limit_per_minute"])

    @app.middleware("http")
    async def guard(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        if not settings.local and request.url.scheme != "https":
            response = JSONResponse({"detail": "HTTPS is required."}, status_code=400)
        else:
            try:
                response = await call_next(request)
            except Exception as error:
                # The message and traceback may contain health values: log the type only.
                log.error("rid=%s unhandled=%s", request_id, type(error).__name__)
                response = JSONResponse(
                    {"detail": "Something went wrong.", "request_id": request_id}, status_code=500
                )
        route = request.scope.get("route")
        log.info(
            "rid=%s method=%s route=%s status=%d ms=%.0f", request_id, request.method,
            getattr(route, "path", "unmatched"), response.status_code,
            (time.perf_counter() - started) * 1000,
        )
        response.headers["X-Request-ID"] = request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if not settings.local:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    # Added after the guard so that CORS headers also cover its error responses.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    def field_errors(errors: list[dict]) -> JSONResponse:
        return JSONResponse({"detail": "Please check these fields.", "errors": errors}, 422)

    def from_pydantic(errors) -> list[dict]:
        # Locations and messages only; submitted values are never echoed.
        return [
            {"field": ".".join(str(p) for p in e["loc"] if p != "body") or "request",
             "message": e["msg"]}
            for e in errors
        ]

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError):
        return field_errors(from_pydantic(error.errors()))

    def repo() -> Repository:
        return app.state.repo

    def consented(uid: str) -> bool:
        if not settings.auth_enabled:
            return True  # the consent screen belongs to the sign-in flow
        user = repo().get_user(uid)
        return bool(user and user.get("consent", {}).get("version") == CONSENT_VERSION)

    # ---------------------------------------------------------------- public

    @app.get("/health")
    def health():
        assessor: Assessor = app.state.assessor
        models = {}
        for disease, item in assessor.bundle.diseases.items():
            if item.lr is not None and item.lgbm is not None:
                paths = ["blend", "lr_only", "lgbm_only"]
            else:
                paths = ["lr_only"] if item.lr is not None else (
                    ["lgbm_only"] if item.lgbm is not None else [])
            models[disease] = paths
        generator = assessor.generator
        return {
            "status": "ok",
            "model_bundle_version": assessor.bundle.version,
            "guideline_version": assessor.guideline_version,
            "scoring_paths": models,
            "gemma_available": bool(generator and generator.available()),
        }

    @app.get("/form-config")
    def form_config():
        form = config("form_fields")
        guidelines = config("guidelines")
        return {
            "acute_symptoms": form["acute_symptoms"],
            "sections": form["sections"],
            "models": form["models"],
            "emergency": {k: guidelines["emergency"][k]
                          for k in ("message", "numbers", "verified")},
            "disclaimer": guidelines["report"]["disclaimer"],
            "consent_version": CONSENT_VERSION,
            "auth_enabled": settings.auth_enabled,
        }

    @app.get("/guidelines")
    def guidelines_endpoint():
        data = config("guidelines")
        return {k: data[k] for k in
                ("version", "levels", "emergency", "bands", "checks", "rules", "interactions")}

    # ---------------------------------------------------------------- signed in

    @app.get("/me")
    def me(user: User = Depends(current_user)):
        record = repo().get_user(user.uid) or {}
        return {
            "consented": consented(user.uid),
            "consent": record.get("consent"),
            "consent_version": CONSENT_VERSION,
            "display_name": record.get("display_name"),
            "email_verified": user.email_verified,
        }

    @app.post("/me/consent")
    def consent(body: ConsentRequest, user: User = Depends(current_user)):
        if body.version != CONSENT_VERSION:
            raise HTTPException(409, "The consent text has changed. Please review it again.")
        record = repo().set_consent(user.uid, body.version, body.display_name)
        return {"consented": True, "consent": record["consent"]}

    @app.post("/assess")
    def assess(payload: dict = Body(...), user: User = Depends(current_user)):
        if not app.state.limiter.allow(user.uid):
            raise HTTPException(429, "Too many requests. Please wait a minute.",
                                headers={"Retry-After": "60"})
        assessor: Assessor = app.state.assessor
        symptoms = payload.get("acute_symptoms")
        known = {s["id"] for s in config("form_fields")["acute_symptoms"]}
        urgent = []
        if isinstance(symptoms, list):
            urgent = list(dict.fromkeys(s for s in symptoms if isinstance(s, str) and s in known))
        if urgent:
            # Safety first: an emergency answer never depends on the rest of the form being
            # valid, on consent or on email verification.
            result = assessor.emergency(urgent, {})
            wants_save = payload.get("save", True) is not False
        else:
            try:
                body = request_model().model_validate(payload)
            except ValidationError as error:
                return field_errors(from_pydantic(error.errors()))
            unknown = [s for s in body.acute_symptoms if s not in known]
            if unknown:
                return field_errors(
                    [{"field": "acute_symptoms", "message": "Choose only listed symptoms."}])
            if not consented(user.uid):
                raise HTTPException(403, "consent_required")
            try:
                values = canonical_values(body.inputs.model_dump(exclude_none=True), body.units)
            except FieldError as error:
                return field_errors(error.errors)
            result = assessor.assess(values)
            wants_save = body.save

        created_at = utc_now()
        saved_id, reason = None, None
        if not wants_save:
            reason = "not_requested"
        elif not consented(user.uid):
            reason = "consent_required"
        elif not user.email_verified and not urgent:
            reason = "email_not_verified"
        else:
            record = {k: result[k] for k in RECORD_KEYS}
            try:
                saved_id = repo().save_assessment(
                    user.uid, {"created_at": created_at, **record})
            except Exception as error:
                if not urgent:
                    raise
                log.error("urgent record not saved: %s", type(error).__name__)
                reason = "storage_error"
        return {**result, "id": saved_id, "saved": saved_id is not None,
                "not_saved_reason": reason, "created_at": created_at}

    @app.post("/whatif")
    def whatif(payload: dict = Body(...), user: User = Depends(current_user)):
        if not app.state.whatif_limiter.allow(user.uid):
            raise HTTPException(429, "Too many requests. Please wait a minute.",
                                headers={"Retry-After": "60"})
        assessor: Assessor = app.state.assessor
        symptoms = payload.get("acute_symptoms")
        known = {s["id"] for s in config("form_fields")["acute_symptoms"]}
        urgent = []
        if isinstance(symptoms, list):
            urgent = list(dict.fromkeys(s for s in symptoms if isinstance(s, str) and s in known))
        if urgent:
            return assessor.emergency(urgent, {})

        try:
            body = whatif_request_model().model_validate(payload)
        except ValidationError as error:
            return field_errors(from_pydantic(error.errors()))
        unknown = [symptom for symptom in body.acute_symptoms if symptom not in known]
        if unknown:
            return field_errors(
                [{"field": "acute_symptoms", "message": "Choose only listed symptoms."}])
        if not consented(user.uid):
            raise HTTPException(403, "consent_required")
        try:
            values = canonical_values(body.inputs.model_dump(exclude_none=True), body.units)
        except FieldError as error:
            return field_errors(error.errors)
        errors = validate_whatif_changes(values, body.changes)
        if errors:
            return field_errors(errors)
        return build_whatif_response(assessor, values, body.changes)

    @app.post("/insights")
    def insights(payload: dict = Body(...), user: User = Depends(current_user)):
        """Most useful next answer and cross-condition levers. Nothing is stored."""
        if not app.state.whatif_limiter.allow(user.uid):
            raise HTTPException(429, "Too many requests. Please wait a minute.",
                                headers={"Retry-After": "60"})
        try:
            body = insights_request_model().model_validate(payload)
        except ValidationError as error:
            return field_errors(from_pydantic(error.errors()))
        known = {s["id"] for s in config("form_fields")["acute_symptoms"]}
        if any(symptom not in known for symptom in body.acute_symptoms):
            return field_errors(
                [{"field": "acute_symptoms", "message": "Choose only listed symptoms."}])
        if body.acute_symptoms:
            # Emergency answers skip every estimate, so there is nothing to refine.
            return {"next_answers": [], "shared_levers": [], "urgent": True}
        if not consented(user.uid):
            raise HTTPException(403, "consent_required")
        try:
            values = canonical_values(body.inputs.model_dump(exclude_none=True), body.units)
        except FieldError as error:
            return field_errors(error.errors)
        assessor: Assessor = app.state.assessor
        baseline = assessor.score_only(values)
        return {
            "model_bundle_version": assessor.bundle.version,
            "next_answers": next_answers(assessor, values, baseline),
            "shared_levers": shared_levers(assessor, values, baseline),
            "explainer": config("whatif")["templates"]["explainer"],
            "urgent": False,
        }

    @app.get("/assessments")
    def list_assessments(
        limit: int = Query(10, ge=1, le=50),
        cursor: str | None = Query(None, max_length=200),
        user: User = Depends(current_user),
    ):
        try:
            items, next_cursor = repo().list_assessments(user.uid, limit, cursor)
        except InvalidCursorError:
            return field_errors([{"field": "cursor", "message": "Invalid page cursor."}])
        summaries = [
            {
                "id": item["id"],
                "created_at": item["created_at"],
                "overall_visit_level": item["overall_visit_level"],
                "overall_visit_text": item["overall_visit_text"],
                "urgent": item["flags"]["urgent"],
                "results": [
                    {k: r[k] for k in ("disease", "name", "band", "status")}
                    for r in item["results"]
                ],
            }
            for item in items
        ]
        return {"items": summaries, "next_cursor": next_cursor}

    def owned(assessment_id: str, uid: str) -> dict:
        record = (
            repo().get_assessment(uid, assessment_id)
            if ASSESSMENT_ID.match(assessment_id) else None
        )
        if record is None:
            # Another user's id looks exactly like a missing one.
            raise HTTPException(404, "Record not found.")
        return record

    @app.get("/assessments/{assessment_id}")
    def get_assessment(assessment_id: str, user: User = Depends(current_user)):
        return owned(assessment_id, user.uid)

    @app.get("/assessments/{assessment_id}/changes")
    def assessment_changes(assessment_id: str, user: User = Depends(current_user)):
        """Compare a saved check with the user's previous one. Both stay as stored."""
        record = owned(assessment_id, user.uid)
        if not record.get("inputs"):
            return {"previous": None}
        previous = previous_record(repo(), user.uid, record)
        return compare_records(record, previous, app.state.assessor.bundle)

    @app.delete("/assessments/{assessment_id}", status_code=204)
    def delete_assessment(assessment_id: str, user: User = Depends(current_user)):
        owned(assessment_id, user.uid)
        repo().delete_assessment(user.uid, assessment_id)

    @app.get("/me/prefill")
    def prefill(user: User = Depends(current_user)):
        items, _ = repo().list_assessments(user.uid, 10)
        for item in items:  # newest record that holds answers (emergency records hold none)
            if item.get("inputs"):
                return {"inputs": {k: item["inputs"][k] for k in PREFILL_FIELDS
                                   if k in item["inputs"]}}
        return {"inputs": {}}

    @app.delete("/me", status_code=204)
    def delete_me(user: User = Depends(current_user)):
        repo().delete_user(user.uid)
        app.state.auth.delete_account(user.uid)

    return app


def app_factory(root_path: str = "") -> FastAPI:
    """For `uvicorn src.api.main:app_factory --factory`."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    app = create_app(root_path=root_path)
    generator = app.state.assessor.generator
    if hasattr(generator, "warm_up"):
        threading.Thread(target=generator.warm_up, daemon=True).start()
    return app
