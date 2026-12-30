"""Flag vague ranking words so the metric gets defined before anyone queries."""

from __future__ import annotations

import re

VAGUE_WORDS = ("biggest", "best", "top", "most", "largest", "worst")

_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(word) for word in VAGUE_WORDS) + r")\b",
    re.IGNORECASE,
)

HINT = (
    "Define the metric before you query. "
    '"Biggest", "best", "top", "most", "largest" and "worst" only mean something '
    "once you say what you are measuring (points, goals, blown leads, and so on)."
)


def find_vague_words(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for match in _PATTERN.finditer(text or ""):
        word = match.group(1).lower()
        if word not in seen:
            seen.add(word)
            found.append(word)
    return found


def warning_for(text: str) -> str | None:
    words = find_vague_words(text)
    if not words:
        return None
    listed = ", ".join(words)
    return f"Vague wording ({listed}). {HINT}"
