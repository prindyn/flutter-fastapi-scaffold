"""Redact incidental PII from free text before it is logged, stored, or sent
to a third-party service (e.g. an LLM provider).

Replaces emails / phone numbers / credit cards / SSNs with stable
``[REDACTED-EMAIL]`` / ``[REDACTED-PHONE]`` / ``[REDACTED-CC]`` /
``[REDACTED-SSN]`` markers. The regexes are intentionally conservative — it is
better to under-redact than to mangle legitimate content that merely looks
PII-shaped. Pin both directions in tests: PII must be redacted; benign numbers
must not be.
"""

from __future__ import annotations

import re

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Phone: requires a leading "+" or an explicit area-code group with parens or
# separators, so plain short numbers (counts, durations) are left alone.
_PHONE_RE = re.compile(
    r"""(?<!\w)
    (?:
        \+\d{1,3}[\s.-]?
        (?:\(\d{1,4}\)|\d{1,4})[\s.-]?
        \d{1,4}[\s.-]?\d{1,4}[\s.-]?\d{1,4}
      |
        \(\d{3}\)[\s.-]?\d{3}[\s.-]?\d{4}
      |
        \d{3}[\s.-]\d{3}[\s.-]\d{4}
    )
    (?!\w)
    """,
    re.VERBOSE,
)

# Credit cards: 13–19 digits, optionally grouped by 4 with spaces/dashes.
_CC_RE = re.compile(r"(?<!\d)(?:\d{4}[\s-]?){3}\d{1,7}(?!\d)")

_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

_REDACTIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (_EMAIL_RE, "[REDACTED-EMAIL]"),
    (_CC_RE, "[REDACTED-CC]"),  # before phone — CC is the bigger digit cluster
    (_SSN_RE, "[REDACTED-SSN]"),
    (_PHONE_RE, "[REDACTED-PHONE]"),
)


def redact_pii(text: str) -> str:
    """Strip emails / phone numbers / credit cards / SSNs from ``text``.

    Idempotent, and cheap enough to call on every input. Returns the input
    verbatim when ``text`` is empty.
    """
    if not text:
        return text
    out = text
    for pattern, marker in _REDACTIONS:
        out = pattern.sub(marker, out)
    return out
