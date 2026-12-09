"""Ingredient order as a concentration signal, and when not to trust it.

Cosmetics list ingredients by descending concentration (anything under ~1% in any order).
US "drug" products (sunscreens, acne treatments) instead list the actives first and then
the *inactive ingredients alphabetically*, so position past the actives says nothing.

``alphabetical_start`` finds that alphabetical run; ``effective_positions`` flattens it so
every ingredient in it gets the same position (all we know is "below the actives").
"""

from __future__ import annotations

import re
from collections.abc import Sequence

# A random list has an 8-long alphabetical run by chance with probability ~1/8! ~ 0.0025%.
MIN_RUN = 8
MIN_SHARE = 0.4


def _key(token: str) -> str:
    return re.sub(r"^[\d,\-\s]+", "", token)  # "1,2-hexanediol" sorts as "hexanediol"


def alphabetical_start(ingredients: Sequence[str]) -> int | None:
    """Index where an alphabetical run begins, or None if the list looks concentration-ordered."""
    n = len(ingredients)
    if n < MIN_RUN:
        return None
    keys = [_key(t) for t in ingredients]
    best_start, best_len, start = 0, 1, 0
    for i in range(1, n):
        if keys[i] < keys[i - 1]:
            start = i
        if i - start + 1 > best_len:
            best_start, best_len = start, i - start + 1
    if best_len >= max(MIN_RUN, MIN_SHARE * n):
        return best_start
    return None


def effective_positions(ingredients: Sequence[str]) -> list[int]:
    """Positions with any alphabetical run flattened to its start."""
    start = alphabetical_start(ingredients)
    return [i if start is None or i < start else start for i in range(len(ingredients))]
