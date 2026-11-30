import re

from src.api.schemas import FieldError, canonical_values
from src.api.whatif import build_response, weight_bounds
from src.common import config
from tests.conftest import PROFILES


def test_templates_avoid_banned_phrases():
    whatif = config("whatif")
    banned_phrases = [phrase.casefold() for phrase in whatif["banned_phrases"]]

    for template in whatif["templates"].values():
        normalized = template.casefold()
        assert not [phrase for phrase in banned_phrases if phrase in normalized]


def test_shift_template_uses_associational_wording():
    assert "tend to" in config("whatif")["templates"]["shift"].casefold()


def _strings(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def _template_pattern(template):
    pattern = re.escape(template)
    for placeholder in re.findall(r"\{[^{}]+\}", template):
        pattern = pattern.replace(re.escape(placeholder), ".+?")
    return re.compile(f"^{pattern}$")


def _lever_values(lever, values):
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


def test_fixture_whatif_wording_is_banned_phrase_free_and_template_based(assessor):
    whatif = config("whatif")
    templates = whatif["templates"]
    guidelines = config("guidelines")
    banned = [phrase.casefold() for phrase in whatif["banned_phrases"]]
    sentence_patterns = [
        _template_pattern(templates["shift"]),
        _template_pattern(templates["measured_bmi"]),
        _template_pattern(
            templates["suggestion_prefix"].replace("{sentence}", templates["shift"])
        ),
        re.compile(
            "^"
            + re.escape(guidelines["insufficient_message"])
            + r" To estimate it, add: .+\.$"
        ),
    ]
    fixed_sentences = set(templates.values()) | {
        guidelines["under_care_message"],
        guidelines["told_untreated_message"],
        guidelines["unavailable_message"],
    }

    for name, fixture in PROFILES.items():
        if name == "out_of_range":
            values = fixture["inputs"]
        else:
            try:
                values = canonical_values(fixture["inputs"], fixture.get("units", {}))
            except FieldError as error:
                raise AssertionError(f"Unexpected invalid fixture profile: {name}") from error

        changes_to_check = [{}]
        for lever in whatif["levers"]:
            field = lever["form_field"]
            changes_to_check.extend(
                {field: value} for value in _lever_values(lever, values)
            )

        for changes in changes_to_check:
            response = build_response(assessor, values, changes)
            strings = list(_strings(response))
            assert not [
                (text, phrase)
                for text in strings
                for phrase in banned
                if phrase in text.casefold()
            ], f"{name} with {changes} contains banned wording"

            sentences = [
                item["sentence"]
                for item in response["conditions"]
                if isinstance(item.get("sentence"), str)
            ]
            sentences.extend(
                item["sentence"]
                for item in response.get("suggestions", [])
                if isinstance(item.get("sentence"), str)
            )
            for sentence in sentences:
                assert sentence in fixed_sentences or any(
                    pattern.fullmatch(sentence) for pattern in sentence_patterns
                ), f"{name} with {changes} has an unconfigured sentence: {sentence}"
