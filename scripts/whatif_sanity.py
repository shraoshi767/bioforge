"""Generate a synthetic-fixture report and measure /whatif latency."""

from __future__ import annotations

import json
import math
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from src.api.main import create_app
from src.api.schemas import FieldError, canonical_values
from src.api.service import Assessor
from src.api.settings import CONSENT_VERSION, Settings
from src.api.whatif import build_response, weight_bounds
from src.common import DOCS_DIR, config, read_yaml
from src.db.repository import InMemoryRepository
from src.models.bundle import load_bundle
from tests.conftest import FakeAuth

FIXTURES = read_yaml(Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "profiles.yaml")


def lever_values(lever: dict, values: dict) -> list:
    field = lever["form_field"]
    if lever["kind"] == "slider":
        bounds = weight_bounds(values)
        if bounds is None:
            return []
        minimum, maximum, _ = bounds
        return sorted({minimum, values[field], maximum})
    if lever["kind"] == "toggle":
        return [False, True]
    if lever["kind"] == "choice" and values.get(field) in lever["options"]:
        return lever["options"]
    return []


def _probability(value: float | None, status: str, kind: str) -> str:
    if value is not None:
        return f"{value * 100:.6f}%"
    if kind == "measured_bmi":
        return f"not applicable (measured BMI; {status})"
    return f"not applicable ({status})"


def _expected_lower(lever_id: str, field: str, current, proposed) -> bool:
    return (
        (lever_id == "weight" and isinstance(current, (int, float))
         and proposed < current)
        or (lever_id == "activity" and current is False and proposed is True)
        or (lever_id == "alcohol" and current is True and proposed is False)
        or (lever_id == "fruit" and current is False and proposed is True)
        or (lever_id == "smoking" and current == "current" and proposed == "former")
    )


def _fixture_values(name: str, fixture: dict) -> tuple[dict | None, str | None]:
    if fixture.get("acute_symptoms"):
        return None, "emergency fixture bypasses simulation"
    try:
        return canonical_values(fixture["inputs"], fixture.get("units", {})), None
    except FieldError:
        return None, "fixture is intentionally out of range and rejected by request validation"


def _format_value(value) -> str:
    return json.dumps(value, ensure_ascii=True)


def _run_sanity(assessor: Assessor) -> tuple[list[str], list[str]]:
    cfg = config("whatif")
    rows = []
    counter_intuitive = []
    for profile_name, fixture in FIXTURES.items():
        values, skip_reason = _fixture_values(profile_name, fixture)
        if skip_reason:
            for lever in cfg["levers"]:
                rows.append(
                    f"| {profile_name} | {lever['id']} | — | — | — | — | — | "
                    f"{skip_reason} |"
                )
            continue

        baseline = build_response(assessor, values, {})
        for lever in cfg["levers"]:
            field = lever["form_field"]
            proposals = lever_values(lever, values)
            if not proposals:
                reason = (
                    "no safe weight range"
                    if lever["kind"] == "slider"
                    else "smoking change unavailable for this answer"
                )
                rows.append(
                    f"| {profile_name} | {lever['id']} | — | — | — | — | — | {reason} |"
                )
                continue

            for proposed in proposals:
                changed = build_response(assessor, values, {field: proposed})
                current = values.get(field)
                expected_lower = _expected_lower(
                    lever["id"], field, current, proposed)
                changed_by_disease = {
                    item["disease"]: item for item in changed["conditions"]
                }
                for before in baseline["conditions"]:
                    after = changed_by_disease[before["disease"]]
                    baseline_probability = before["baseline"]["probability"]
                    simulated_probability = after["simulated"]["probability"]
                    delta = (
                        None
                        if baseline_probability is None or simulated_probability is None
                        else (simulated_probability - baseline_probability) * 100
                    )
                    flag = (
                        "COUNTER-INTUITIVE"
                        if expected_lower and delta is not None and delta > 1.0
                        else ""
                    )
                    if flag:
                        counter_intuitive.append(
                            f"| {profile_name} | {lever['id']}={_format_value(proposed)} | "
                            f"{before['disease']} | {delta:+.6f} pp |"
                        )
                    if before["kind"] == "measured_bmi":
                        baseline_text = _probability(
                            baseline_probability, before["status"], before["kind"])
                        simulated_text = _probability(
                            simulated_probability, after["status"], after["kind"])
                        bmi = changed.get("bmi")
                        delta_text = (
                            f"BMI {bmi['baseline']:.1f} -> {bmi['simulated']:.1f}"
                            if bmi else "—"
                        )
                    else:
                        baseline_text = _probability(
                            baseline_probability, before["status"], before["kind"])
                        simulated_text = _probability(
                            simulated_probability, after["status"], after["kind"])
                        delta_text = f"{delta:+.6f} pp" if delta is not None else "—"
                    rows.append(
                        f"| {profile_name} | {lever['id']}={_format_value(proposed)} | "
                        f"{before['disease']} | {baseline_text} | {simulated_text} | "
                        f"{delta_text} | {flag} |"
                    )
    return rows, counter_intuitive


def _measure_latency(assessor: Assessor) -> tuple[list[float], str]:
    settings = Settings(
        app_env="local",
        db_backend="memory",
        assess_rate_per_minute=1000,
    )
    repository = InMemoryRepository()
    repository.set_consent("alice", CONSENT_VERSION, None)
    app = create_app(settings, repository, FakeAuth(), assessor)
    app.state.whatif_limiter.per_minute = 250
    payload = FIXTURES["obese"] | {"changes": {}}
    headers = {"Authorization": "Bearer token-alice"}
    durations = []
    with TestClient(app) as client:
        for _ in range(200):
            started = time.perf_counter()
            response = client.post("/whatif", json=payload, headers=headers)
            durations.append((time.perf_counter() - started) * 1000)
            if response.status_code != 200:
                raise RuntimeError(
                    f"/whatif benchmark call failed: {response.status_code} "
                    f"{response.text}"
                )
    return durations, (
        f"{platform.platform()} ({platform.machine()}, "
        f"{platform.processor() or 'processor not reported'})"
    )


def build_report() -> str:
    bundle = load_bundle()
    assessor = Assessor(bundle, generator=None)
    rows, counter_intuitive = _run_sanity(assessor)
    durations, machine = _measure_latency(assessor)
    ordered = sorted(durations)
    p95 = ordered[math.ceil(0.95 * len(ordered)) - 1]
    whatif_limit = config("whatif")["limits"]["rate_limit_per_minute"]

    report = [
        "# What-if simulator sanity report",
        "",
        f"- Generated (UTC): {datetime.now(UTC).isoformat(timespec='seconds')}",
        f"- Model bundle: `{bundle.version}`",
        "- Inputs: synthetic profiles in `tests/fixtures/profiles.yaml`; "
        "no raw or locked data used.",
        "- Counter-intuitive means a model probability rises by more than 1.0 percentage point "
        "for a configured lower-estimate scenario. This is a diagnostic flag, not a causal or "
        "clinical claim.",
        "",
        "## Counter-intuitive shifts",
        "",
    ]
    if counter_intuitive:
        report.extend([
            "| Profile | Change | Condition | Increase |",
            "|---|---|---|---:|",
            *counter_intuitive,
        ])
    else:
        report.append("No counter-intuitive shifts were observed in the evaluated scenarios.")

    report.extend([
        "",
        "## Latency",
        "",
        "- 200 sequential `/whatif` calls through FastAPI `TestClient`; each used the high-risk "
        "synthetic `obese` profile with empty changes (including suggestion scoring).",
        f"- Test-only limiter raised to 250 calls/minute (configured application limit: "
        f"{whatif_limit}/minute) so the 200-call benchmark could complete.",
        f"- Median: **{median(durations):.3f} ms**.",
        f"- 95th percentile (nearest-rank): **{p95:.3f} ms**.",
        f"- Performance target (<150 ms p95): **{'met' if p95 < 150 else 'not met'}**.",
        f"- Machine: `{machine}`.",
        "",
        "## Baseline vs simulated probabilities",
        "",
        "Probabilities below are the model output as returned; no calibration or output values "
        "were altered. Measured-BMI obesity rows are not model probabilities.",
        "",
        "| Profile | Lever value | Condition | Baseline probability | Simulated probability | "
        "Difference | Flag / note |",
        "|---|---|---|---:|---:|---:|---|",
        *rows,
        "",
    ])
    return "\n".join(report)


def main() -> None:
    report = build_report()
    output = DOCS_DIR / "WHATIF_SANITY.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    print(report)
    print(f"\nSaved report to {output}")


if __name__ == "__main__":
    main()
