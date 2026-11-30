"""Feature 2: what changed between a saved check and the one before it.

Works only from the two stored snapshots: nothing is rescored, so an old record keeps the
model version it was made with. When the versions differ, the response says so.
"""

from __future__ import annotations

from src.api.schemas import form_fields
from src.common import DISEASE_NAMES, DISEASES, config
from src.db.repository import Repository, encode_cursor
from src.insights.common import (
    field_label,
    fields_for_columns,
    fields_for_feature,
    format_answer,
    percent,
)

BAND = {"low": "Low", "medium": "Medium", "high": "High", None: "none"}


def previous_record(repo: Repository, uid: str, record: dict) -> dict | None:
    """The newest older record that holds answers (emergency records hold none)."""
    limit = config("insights")["changes"]["max_lookback"]
    cursor = encode_cursor(record["created_at"], record["id"])
    seen = 0
    while cursor and seen < limit:
        page, cursor = repo.list_assessments(uid, min(10, limit - seen), cursor)
        seen += len(page)
        for item in page:
            if item.get("inputs") and item.get("results"):
                return item
    return None


_bundle_cache: dict = {}


def _columns_by_disease(version: str, fallback) -> dict[str, set[str]]:
    """Form fields each disease's estimate used, from the record's own model bundle.

    A bundle folder that is no longer on disk falls back to the running bundle.
    """
    from src.models.bundle import load_bundle  # local import: only needed for column lists

    bundle = _bundle_cache.get(version)
    if bundle is None:
        bundle = load_bundle(version)
        if bundle.diseases:
            _bundle_cache[version] = bundle
        else:
            bundle = fallback
    out = {}
    for disease in DISEASES:
        item = bundle.diseases.get(disease) if bundle else None
        out[disease] = fields_for_columns(item.settings["columns"]) if item else set()
    return out


def _contribution(result: dict, field: str) -> float:
    """Summed stored contribution of the factors that come from one form field."""
    return sum(
        float(factor.get("contribution") or 0.0)
        for factor in result.get("factors") or []
        if field in fields_for_feature(factor.get("feature", ""))
    )


def compare(current: dict, previous: dict | None, fallback_bundle=None) -> dict:
    cfg = config("insights")["changes"]
    t = cfg["templates"]
    if previous is None:
        return {"previous": None}

    fields = form_fields()
    before_inputs, after_inputs = previous.get("inputs") or {}, current.get("inputs") or {}
    changed = [
        name for name in fields
        if before_inputs.get(name) != after_inputs.get(name)
    ]
    inputs_changed = [
        {"field": name, "label": field_label(name),
         "before": format_answer(name, before_inputs.get(name)),
         "after": format_answer(name, after_inputs.get(name))}
        for name in changed
    ]
    used = _columns_by_disease(current["model_bundle_version"], fallback_bundle)

    before = {r["disease"]: r for r in previous.get("results") or []}
    after = {r["disease"]: r for r in current.get("results") or []}
    diseases = []
    for disease in DISEASES:
        a, b = after.get(disease), before.get(disease)
        if not a or not b:
            continue
        a_ok, b_ok = a.get("status") == "ok", b.get("status") == "ok"
        if not a_ok and not b_ok:
            continue
        name = DISEASE_NAMES[disease]
        item = {
            "disease": disease, "name": name,
            "before": {"band": b.get("band"), "probability": b.get("probability"),
                       "status": b.get("status")},
            "after": {"band": a.get("band"), "probability": a.get("probability"),
                      "status": a.get("status")},
            "delta_points": None, "band_changed": False, "drivers": [], "sentences": [],
        }
        if a_ok and b_ok and (a.get("probability") is None or b.get("probability") is None):
            # Obesity judged from measured BMI has a band but no estimate to compare.
            item["band_changed"] = a["band"] != b["band"]
            if item["band_changed"]:
                item["sentences"].append(t["band"].format(before=BAND[b["band"]],
                                                          after=BAND[a["band"]]))
        elif a_ok and b_ok:
            delta = (a["probability"] - b["probability"]) * 100
            item["delta_points"] = round(delta, 1)
            item["band_changed"] = a["band"] != b["band"]
            pb, pa = percent(b["probability"]), percent(a["probability"])
            item["sentences"].append(
                (t["same"] if pb == pa else t["moved"]).format(
                    disease=name.lower(), before=pb, after=pa))
            if item["band_changed"]:
                item["sentences"].append(t["band"].format(before=BAND[b["band"]],
                                                          after=BAND[a["band"]]))
            drivers = [n for n in changed if n in used[disease]]
            weight = {n: abs(_contribution(a, n) - _contribution(b, n)) for n in drivers}
            drivers.sort(key=lambda n: -weight[n])
            item["drivers"] = [
                {"field": n, "label": field_label(n),
                 "before": format_answer(n, before_inputs.get(n)),
                 "after": format_answer(n, after_inputs.get(n))}
                for n in drivers
            ]
            if drivers:
                listing = "; ".join(f"{d['label']}: {d['before']} → {d['after']}"
                                    for d in item["drivers"])
                item["sentences"].append(t["drivers"].format(list=listing))
            elif item["delta_points"] != 0:
                item["sentences"].append(t["no_drivers"])
        elif a_ok:
            item["sentences"].append(t["new"])
        else:
            item["sentences"].append(t["gone"])
        diseases.append(item)

    same_version = previous.get("model_bundle_version") == current.get("model_bundle_version")
    return {
        "previous": {"id": previous["id"], "created_at": previous["created_at"],
                     "overall_visit_level": previous.get("overall_visit_level"),
                     "overall_visit_text": previous.get("overall_visit_text")},
        "current": {"id": current["id"], "created_at": current["created_at"],
                    "overall_visit_level": current.get("overall_visit_level"),
                    "overall_visit_text": current.get("overall_visit_text")},
        "same_model_version": same_version,
        "version_note": None if same_version else cfg["version_note"],
        "inputs_changed": inputs_changed,
        "diseases": diseases,
    }
