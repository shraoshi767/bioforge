"""Doctor-visit advice. Rule driven and transparent; the model only supplies bands."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.common import DISEASE_NAMES, DISEASES, config
from src.rules.expressions import evaluate

URINE_LEVELS = {"negative": 0, "trace": 1, "1+": 2, "2+": 3, "3+": 4}
VALUE_VARIABLES = (
    "age", "sex", "sbp", "dbp", "glucose", "fasting_glucose", "random_glucose", "hba1c", "egfr",
    "urine_protein_level", "bmi", "waist_cm",
)


@dataclass
class Advice:
    level: str
    level_text: str
    reasons: list[str] = field(default_factory=list)
    suggested_checks: list[dict] = field(default_factory=list)
    fired_rules: list[str] = field(default_factory=list)
    unverified_rules: list[str] = field(default_factory=list)
    unverified_diseases: list[str] = field(default_factory=list)


def guidelines() -> dict:
    return config("guidelines")


def build_context(values: dict, bands: dict, known: set[str]) -> dict:
    context = {name: values.get(name) for name in VALUE_VARIABLES}
    urine = values.get("urine_protein")
    context["urine_protein_level"] = URINE_LEVELS.get(urine) if urine else None
    glucose, kind = values.get("glucose"), values.get("glucose_type")
    # An unknown sample time is treated as random: the higher thresholds apply.
    context["fasting_glucose"] = glucose if kind == "fasting" else None
    context["random_glucose"] = glucose if kind != "fasting" else None
    for disease in DISEASES:
        context[f"band_{disease}"] = bands.get(disease)
        context[f"known_{disease}"] = disease in known
    return context


def emergency_advice(symptoms: list[str]) -> Advice:
    spec = guidelines()["emergency"]
    labels = {s["id"]: s["label"] for s in config("form_catalog")["acute_symptoms"]}
    reasons = [spec["message"], spec["reason"]]
    reasons += [f"Reported: {labels[s]}" for s in symptoms if s in labels]
    unverified = [] if spec["verified"] else ["EMERGENCY-NUMBERS"]
    return Advice(
        "emergency", guidelines()["levels"]["emergency"]["text"], reasons,
        fired_rules=["ACUTE-SYMPTOMS"], unverified_rules=unverified,
    )


def advise(values: dict, bands: dict, known: set[str] | None = None) -> Advice:
    """Combine value rules, band rules and interaction rules; the level is the maximum.

    values: canonical entered values; bands: disease -> band for diseases that were scored.
    """
    cfg = guidelines()
    ranks = {name: spec["rank"] for name, spec in cfg["levels"].items()}
    context = build_context(values, bands, known or set())
    hits: list[tuple[int, str]] = []  # (rank, reason)
    fired, unverified, unverified_diseases = [], [], set()
    checks: dict[str, dict] = {}

    def add_check(check_id: str, trigger_verified: bool = True) -> None:
        spec = cfg["checks"][check_id]
        checks.setdefault(check_id, {
            "id": check_id,
            "name": spec["name"],
            "reason": spec["reason"],
            "guideline": spec["guideline"],
            "citation": spec["citation"],
            "verified": bool(spec["verified"]),
        })
        checks[check_id]["verified"] &= bool(trigger_verified)

    def record(rule_id: str, level: str, reason: str, verified: bool, disease=None) -> None:
        fired.append(rule_id)
        hits.append((ranks[level], reason))
        if not verified:
            unverified.append(rule_id)
            if disease:
                unverified_diseases.add(disease)

    for rule in [*cfg["rules"], *cfg["interactions"]]:
        if evaluate(rule["condition"], context):
            record(rule["id"], rule["level"], rule["advice"], rule["verified"], rule["disease"])
            if rule.get("suggested_check"):
                add_check(rule["suggested_check"], rule["verified"])

    band_rules = cfg["bands"]
    for disease in DISEASES:
        band = bands.get(disease)
        if band in (None, "low"):
            continue
        spec = band_rules[band]
        reason = spec["reason"].format(disease=DISEASE_NAMES[disease].lower())
        fired.append(f"{spec['id']}:{disease}")
        hits.append((ranks[spec["level"]], reason))
        for check_id in cfg["band_checks"][disease]:
            add_check(check_id)

    several = band_rules["several_medium"]
    if sum(1 for b in bands.values() if b == "medium") >= several["count"]:
        record(several["id"], several["level"], several["reason"], several["verified"])

    top = max((rank for rank, _ in hits), default=0)
    level = next(name for name, rank in ranks.items() if rank == top)
    # Most urgent reasons first, without repeats.
    reasons = list(dict.fromkeys(r for _, r in sorted(hits, key=lambda h: -h[0]) if r))
    if level == "routine":
        reasons = [cfg["routine_advice"]]
    if level == "emergency":
        reasons.insert(0, cfg["emergency"]["message"])
    return Advice(
        level, cfg["levels"][level]["text"], reasons, list(checks.values()), fired,
        list(dict.fromkeys(unverified)), sorted(unverified_diseases),
    )
