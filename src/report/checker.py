"""Deterministic check that a generated report adds nothing to its data (spec 13.3)."""

from __future__ import annotations

import json
import re

from src.common import DISEASE_NAMES, config

NUMBER = re.compile(r"(?<![A-Za-z0-9.])\d+(?:\.\d+)?(?![A-Za-z0-9])(?!\.\d)")
NUMBER_WORDS = (
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "twelve",
    "twenty", "thirty", "half", "twice", "daily", "weekly", "monthly", "yearly", "annually",
)
BAND_PHRASES = re.compile(
    r"\b(low|medium|moderate|high)(?:\s+estimated)?\s+(?:risk|band)\b", re.IGNORECASE
)
# A capitalised phrase ending in "guideline(s)", such as an organisation's guideline.
GUIDELINE_NAME = re.compile(r"(?:\b[A-Z][\w&-]*[ \t]+){1,6}[Gg]uidelines?\b")
CITED_GUIDELINE = re.compile(r"\bguideline\s*:\s*([^\n]+)", re.IGNORECASE)
LIST_MARKER = re.compile(r"^\s*(?:\d+[.)]|[-*+])\s+", re.MULTILINE)
HEADING = re.compile(r"^#{1,6}\s*(.+?)\s*$", re.MULTILINE)


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*_`>]", "", text)).strip().lower()


def _has_term(text: str, term: str) -> bool:
    return re.search(rf"(?<![a-z0-9-]){re.escape(term)}(?![a-z0-9-])", text) is not None


def sections(report: str) -> dict[str, str]:
    """Heading (lower case) -> body text."""
    matches = list(HEADING.finditer(report))
    out = {}
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(report)
        title = _normalise(match.group(1))
        out[title] = out.get(title, "") + report[match.end():end]
    return out


def check_report(report: str, data: dict) -> list[str]:
    """Return a list of problems; an empty list means the report may be shown."""
    problems: list[str] = []
    rules = config("guidelines")["report"]
    source = _normalise(json.dumps(data, ensure_ascii=False))
    text = _normalise(report)
    parts = sections(report)

    # 6. Disclaimer, verbatim.
    disclaimer = _normalise(data["disclaimer"])
    if disclaimer not in text:
        problems.append("disclaimer missing or altered")
    body = text.replace(disclaimer, " ")

    # 5. Banned phrases.
    for phrase in rules["banned_phrases"]:
        if _has_term(body, phrase):
            problems.append(f"banned phrase: {phrase}")

    # 1 and 2. Tests, guidelines and medicines may only be named if the data names them.
    for group, terms in rules["restricted_terms"].items():
        for term in terms:
            if _has_term(body, term) and not _has_term(source, term):
                problems.append(f"{group} term not in the data: {term}")
    for match in GUIDELINE_NAME.findall(re.sub(r"[*_`]", "", report)):
        if _normalise(match) not in source:
            problems.append("a guideline name is not in the data")
    guideline_names = [_normalise(c["guideline"]) for c in data["suggested_checks"]]
    for cited in CITED_GUIDELINE.findall(report):
        if not any(_normalise(cited).startswith(name) for name in guideline_names):
            problems.append("a cited guideline is not in the data")
    allowed_checks = [_normalise(c["name"]) for c in data["suggested_checks"]]
    check_section = parts.get("suggested checks")
    if check_section is None:
        problems.append("missing section: Suggested checks")
    else:
        for line in check_section.splitlines():
            if re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", line):
                item = _normalise(LIST_MARKER.sub("", line))
                if not any(item.startswith(name) for name in allowed_checks):
                    problems.append("a listed check is not in suggested_checks")
        for name in allowed_checks:
            if name not in _normalise(check_section):
                problems.append(f"suggested check omitted: {name}")

    # 3. Numbers.
    allowed_numbers = {float(n) for n in NUMBER.findall(source)}
    for number in NUMBER.findall(_normalise_numbers(report)):
        if float(number) not in allowed_numbers:
            problems.append(f"number not in the data: {number}")
    for word in NUMBER_WORDS:
        if _has_term(body, word) and not _has_term(source, word):
            problems.append(f"quantity word not in the data: {word}")

    # 4. Visit level.
    levels = config("guidelines")["levels"]
    advice = _normalise(parts.get("overall advice", ""))
    wanted = _normalise(data["overall_visit_text"])
    if wanted not in advice:
        problems.append("overall advice does not state the visit level")
    for name, spec in levels.items():
        phrase = _normalise(spec["text"])
        if name != data["overall_visit_level"] and phrase in body and phrase not in source:
            problems.append(f"a different visit level appears: {spec['text']}")
    first = HEADING.search(report)
    if not first or _normalise(first.group(1)) != "overall advice":
        problems.append("the report must start with the Overall advice section")

    # 4. Bands.
    names = {_normalise(n) for n in DISEASE_NAMES.values()}
    for disease in data["diseases"]:
        title = _normalise(disease["name"])
        section = parts.get(title)
        if section is None:
            problems.append(f"missing section: {disease['name']}")
            continue
        cleaned = _normalise(section)
        if _normalise(disease["status_line"]) not in cleaned:
            problems.append(f"{disease['name']}: band or status line missing or wrong")
        labels = [_normalise(f["label"]) for f in disease["factors"]]
        if disease["status"] == "ok" and labels and not any(x in cleaned for x in labels):
            problems.append(f"{disease['name']}: reasons are missing")
        for factor in disease["factors"]:
            stated_way = re.search(
                re.escape(_normalise(factor["label"]))
                + r"\W{0,3}(?:it )?(raise[sd]|lower(?:s|ed))",
                cleaned,
            )
            if stated_way and stated_way.group(1)[:5] != factor["direction"][:5]:
                problems.append(f"{disease['name']}: a factor's direction is reversed")
        for found in re.findall(r"\b(?:band|status)\s*:\s*([a-z ,]+)", cleaned):
            expected = _normalise(disease["status_line"]).split(": ", 1)[1].split(";", 1)[0].strip()
            if not found.startswith(expected):
                problems.append(f"{disease['name']}: conflicting band or status")
        stated = {"medium" if b == "moderate" else b for b in
                  (m.lower() for m in BAND_PHRASES.findall(cleaned))}
        if stated - {disease["band"]}:
            problems.append(f"{disease['name']}: a different band is described")
    for title in parts:
        if title in names and title not in {_normalise(d["name"]) for d in data["diseases"]}:
            problems.append(f"unexpected disease section: {title}")
    allowed_titles = names | {"overall advice", "suggested checks", "important note"}
    for title in parts:
        if title not in allowed_titles:
            problems.append(f"unexpected section: {title}")
    return list(dict.fromkeys(problems))


def _normalise_numbers(report: str) -> str:
    """Strip list markers and formatting so only content numbers remain."""
    return re.sub(r"[*_`]", "", LIST_MARKER.sub("", report))
