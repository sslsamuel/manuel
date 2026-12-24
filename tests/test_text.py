"""Unicode normalisation of untrusted text (D-017)."""

from __future__ import annotations

import pytest

from app.text import normalise_text
from tests.conftest import make_request


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("\uff42\uff52\uff41\uff4b\uff45\uff53", "brakes"),  # fullwidth letters
        ("bra\u200bkes", "brakes"),  # zero-width space
        ("smo\u00adke", "smoke"),  # soft hyphen
        ("a\u202eb", "ab"),  # right-to-left override (display spoofing)
        ("\uff1c/tag\uff1e", "</tag>"),  # fullwidth angle brackets become ASCII (then neutralised by the prompt builder)
        ("line1\nline2\tend", "line1\nline2\tend"),  # newlines and tabs kept
        ("bell\x07char", "bell char"),  # other control characters replaced
        ("café, 82,000 miles", "café, 82,000 miles"),  # ordinary text unchanged
    ],
)
def test_normalise_text(raw: str, expected: str) -> None:
    assert normalise_text(raw) == expected


def test_description_is_normalised_at_the_input_boundary() -> None:
    assert make_request("my bra\u200bkes are squeaking a little").description == "my brakes are squeaking a little"


def test_length_limit_applies_after_normalisation() -> None:
    """Invisible characters cannot be used to pad a too-short description past the minimum."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        make_request("short" + "\u200b" * 20)
