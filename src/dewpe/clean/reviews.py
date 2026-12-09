"""Review text helpers: typography cleanup and spotting gifted (incentivized) reviews."""

from __future__ import annotations

import re

import pandas as pd

_TYPOGRAPHY = str.maketrans(
    {"’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "—": " - ", "–": "-"}
)

# Sephora's dataset has no "incentivized" column, but gifted reviewers usually say so.
_GIFTED = re.compile(
    r"\b(?:received|got|was sent|were sent|been sent)\s+(?:this|it|the product|these)\b[^.!?]{0,60}?"  # noqa: E501
    r"\b(?:free|compl[ie]mentary|gift(?:ed)?|for testing|to (?:try|test|review))\b"
    r"|\bgifted\b|\bcompl[ie]mentary\b|\bin exchange for (?:my|an|a) (?:honest |unbiased )?review\b"
    r"|\binfluenster\b|\bvoxbox\b|\bfree (?:sample|product) (?:from|in exchange|to (?:try|test))",
    re.IGNORECASE,
)
# Unambiguous markers: a brand or review programme sent it.
_SPONSORED = re.compile(
    r"\bcompl[ie]mentary\b|\bin exchange for\b|\binfluenster\b|\bvoxbox\b|\bfor free\b"
    r"|\bfree (?:sample|product)\b|\bgifted (?:by|from) (?!my\b|a friend|her\b|his\b)",
    re.IGNORECASE,
)
# A present from family or friends is not an incentive.
_PERSONAL_GIFT = re.compile(
    r"\bgift(?:ed)?\s+(?:from|for|by|to)\s+(?:my|a friend|her|his|our|me)\b"
    r"|\b(?:birthday|christmas|holiday|bday)\s+(?:gift|present)\b",
    re.IGNORECASE,
)


def normalize_text(text: str) -> str:
    """Curly quotes to straight ones, so "didn’t" and "didn't" look the same to the rules."""
    return text.translate(_TYPOGRAPHY) if isinstance(text, str) else ""


def is_gifted(texts: pd.Series) -> pd.Series:
    t = texts.fillna("")
    sponsored = t.str.contains(_SPONSORED)
    maybe = t.str.contains(_GIFTED)
    return sponsored | (maybe & ~t.str.contains(_PERSONAL_GIFT))
