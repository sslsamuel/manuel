"""Unicode normalisation of untrusted free text (NFR-02, FR-03).

Applied to the description at the input boundary, before the safety screen,
PII redaction and prompt building, so every later step sees the same canonical
text. Added after the prompt-injection suite (#17) showed that fullwidth
letters, zero-width spaces and soft hyphens let red-flag phrases evade the
deterministic rules, and that fullwidth angle brackets could spoof the prompt's
data delimiters (D-017).

Known limitation: cross-script homoglyphs (e.g. Cyrillic 'а' for Latin 'a') are
different letters, not compatibility variants, so NFKC does not map them.
"""

from __future__ import annotations

import unicodedata

_KEEP_CONTROLS = {"\n", "\t"}


def normalise_text(text: str) -> str:
    """NFKC-normalise, drop invisible format characters, replace other control characters with spaces."""
    text = unicodedata.normalize("NFKC", text)
    out = []
    for ch in text:
        category = unicodedata.category(ch)
        if category == "Cf":  # zero-width spaces/joiners, soft hyphen, bidi overrides
            continue
        if category == "Cc" and ch not in _KEEP_CONTROLS:  # other control characters
            out.append(" ")
            continue
        out.append(ch)
    return "".join(out)
