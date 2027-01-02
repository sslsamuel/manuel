"""FR-04: obvious PII redaction. All values are synthetic.

Phone numbers use Ofcom's ranges reserved for drama (07700 900xxx, 01632 960xxx).
"""

from __future__ import annotations

import pytest

from app.pii import redact


@pytest.mark.parametrize(
    ("text", "secret", "label"),
    [
        ("Email me at jane.doe@example.com please", "jane.doe@example.com", "EMAIL"),
        ("Call 07700 900123 after 5pm", "07700 900123", "PHONE"),
        ("Call +44 7700 900456", "+44 7700 900456", "PHONE"),
        ("Landline 01632 960001", "01632 960001", "PHONE"),
        ("Reg is AB12 CDE", "AB12 CDE", "REGISTRATION"),
        ("Old plate A123 BCD", "A123 BCD", "REGISTRATION"),
        ("I live at SW1A 1AA", "SW1A 1AA", "POSTCODE"),
        ("VIN WVWZZZ1JZXW000001 on the logbook", "WVWZZZ1JZXW000001", "VIN"),
        ("Hi, my name is Jane Smith and", "Jane Smith", "NAME"),
    ],
)
def test_pii_redacted(text: str, secret: str, label: str) -> None:
    result = redact(text)
    assert secret not in result.text
    assert f"[REDACTED_{label}]" in result.text
    assert label in result.redacted_types


@pytest.mark.parametrize(
    "text",
    [
        "My X5 has 82000 miles and the A4 next door is fine. Pedal at 30 mph.",
        "my x5 has a rattle and the a4 and c200 are fine",  # lowercase older-format lookalikes
        "the mk7 golf did 45000 miles in 2019 and now the abs light flickers",
    ],
)
def test_vehicle_text_not_over_redacted(text: str) -> None:
    result = redact(text)
    assert result.text == text
    assert result.redacted_types == ()


def test_multiple_types_in_one_text() -> None:
    result = redact("I'm on 07700 900123 or jane@example.com, car AB12 CDE")
    assert set(result.redacted_types) == {"EMAIL", "PHONE", "REGISTRATION"}


@pytest.mark.parametrize("text", ["reg ab12 cde", "reg is Ab12cde"])
def test_lowercase_current_format_plate_redacted(text: str) -> None:
    result = redact(text)
    assert "REGISTRATION" in result.redacted_types
    assert "ab12" not in result.text.lower()


def test_known_limitation_lowercase_older_format_plate_missed() -> None:
    """Documented: lowercase older-format plates are not detected (avoids redacting 'my x5 has')."""
    assert "a123 bcd" in redact("old plate a123 bcd").text


def test_known_limitation_uncued_name_missed() -> None:
    """Documented: names without a cue phrase are not detected."""
    assert "Jane" in redact("Jane says the clutch slips").text
    assert "Jane Smith" in redact("Jane Smith here, the clutch slips").text


@pytest.mark.parametrize(
    "text",
    [
        "The battery warning light keeps flickering. I'm Jane Smith, call me on the number.",  # eval case PII-01 (D-028)
        "I’m Jane Smith and the clutch slips",  # curly apostrophe, as typed on phones
        "Im Jane Smith, the clutch slips",
        "I am Jane Smith. The clutch slips",
        "my name's Jane Smith",
        "It's Jane Smith here",
        "Please speak to Jane Smith about it",
        "You can call me Jane Smith",
        "The clutch slips. Thanks, Jane Smith",
        "The clutch slips.\nRegards,\nJane Smith",
    ],
)
def test_names_after_common_lead_ins_are_redacted(text: str) -> None:
    result = redact(text)
    assert "Jane" not in result.text and "Smith" not in result.text
    assert "[REDACTED_NAME]" in result.text and "NAME" in result.redacted_types


def test_name_cue_keeps_the_lead_in_text() -> None:
    assert redact("Thanks, Jane").text == "Thanks, [REDACTED_NAME]"


def test_name_with_apostrophe_or_hyphen_fully_redacted() -> None:
    for name in ("Sean O'Brien", "Anna Smith-Jones"):
        assert redact(f"I'm {name}, the clutch slips").text == "I'm [REDACTED_NAME], the clutch slips"


def test_accepted_over_redaction_after_a_cue() -> None:
    """Documented (D-028): a capitalised word after a cue is treated as a name. Privacy-safe; the safety
    rules still see the original text, and make/model are sent separately as vehicle context."""
    assert redact("I am Worried about the clutch").text == "I am [REDACTED_NAME] about the clutch"
    assert "Ford" not in redact("this is Ford Focus with a noisy clutch").text


@pytest.mark.parametrize("text", ["I am worried about the clutch", "it's making a noise", "thanks, the clutch slips"])
def test_lowercase_words_after_a_cue_are_kept(text: str) -> None:
    assert redact(text).text == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Text me on 07700 900456 if needed", "Text me on [REDACTED_PHONE] if needed"),
        ("07700900456 thanks", "[REDACTED_PHONE] thanks"),
        ("Call 01632 960 001 after 5pm", "Call [REDACTED_PHONE] after 5pm"),
        ("Ring 07700-900-456.", "Ring [REDACTED_PHONE]."),
    ],
)
def test_phone_redaction_keeps_the_following_separator(text: str, expected: str) -> None:
    """Only separators between digits belong to the number (#37: "[REDACTED_PHONE]if needed")."""
    assert redact(text).text == expected

