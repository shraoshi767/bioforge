"""Deterministic report from the same data, with no language model. Must always work."""

from __future__ import annotations


def render(data: dict) -> str:
    lines = ["## Overall advice", "", f"**{data['overall_visit_text']}**", ""]
    lines += [f"- {reason}" for reason in data["overall_visit_reasons"]]
    for disease in data["diseases"]:
        lines += ["", f"## {disease['name']}", "", disease["status_line"], ""]
        if disease["status"] != "ok":
            if disease.get("message"):
                lines.append(disease["message"])
            continue
        raises = [f["label"] for f in disease["factors"] if f["direction"] == "raises"]
        lowers = [f["label"] for f in disease["factors"] if f["direction"] == "lowers"]
        if raises:
            lines.append("Factors that pushed this estimate up: " + "; ".join(raises) + ".")
        if lowers:
            lines += ["", "Factors that pushed this estimate down: " + "; ".join(lowers) + "."]
        if not raises and not lowers:
            lines.append("No individual factor stood out for this estimate.")
        if disease.get("message"):
            lines += ["", disease["message"]]
        if disease["prototype_only"]:
            lines += ["", "This is a prototype-grade estimate."]
        if disease["population_caveat"]:
            lines += ["", "It is based on data that is not confirmed to represent people in India."]
    lines += ["", "## Suggested checks", ""]
    if data["suggested_checks"]:
        for check in data["suggested_checks"]:
            mark = "" if check["verified"] else " (unverified guideline)"
            lines.append(
                f"- **{check['name']}**: {check['reason']} Guideline: {check['guideline']}{mark}."
            )
    else:
        lines.append("No specific follow-up checks are suggested from these answers.")
    lines += ["", "## Important note", ""]
    lines += [f"- {note}" for note in data["notes"]]
    lines += ["", data["disclaimer"]]
    return "\n".join(lines).strip() + "\n"
