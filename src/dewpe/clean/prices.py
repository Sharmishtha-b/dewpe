"""Parse Sephora size strings into comparable amounts so we can compare unit prices.

Sticker price lies: a $12 tube of 15 ml costs more per ml than a $40 bottle of 100 ml.
Everything downstream compares ``unit_price`` instead.

Size strings look like ``"1.7 oz/ 50 mL"``, ``".5 oz / 15 mL"``, ``"2 x 1 oz/ 30 ml"``,
``"1 oz"``, ``"1.7 oz/ 48 g"``, ``"30 pads"``, ``"5 masks"``.

Units:
- ``ml``: liquids and creams. Metric wins: ml, then grams (treated as ~ml, close enough for
  water-based skincare), then oz -> ml. Metric goes first because the oz half of the string is
  where the scrape has typos (``"5 oz/ 14 g"`` for a 0.5 oz eye balm). ``size_basis`` records
  which one was used.
- ``count``: masks, pads, capsules, patches... compared per piece, never against ml.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

OZ_TO_ML = 29.5735

_NUM = r"(\d*\.?\d+)"
_ML = re.compile(_NUM + r"\s*ml\b", re.I)
_OZ = re.compile(_NUM + r"\s*(?:fl\.?\s*)?oz\b", re.I)
_G = re.compile(_NUM + r"\s*g\b", re.I)
_MULTIPACK = re.compile(r"^\s*(\d+)\s*x\s+", re.I)
_COUNT = re.compile(
    r"(\d+)\s*(?:x\s*)?(?:[a-z-]+\s+)?"
    r"(masks?|pads?|capsules?|tablets?|softgels?|gummies|patches|patch|pairs?|sheets?|vials?|"
    r"wipes?|treatments?|ampoules?|pieces?|strips?|packs?)\b",
    re.I,
)


@dataclass(frozen=True)
class Size:
    amount: float
    unit: str  # "ml" or "count"
    basis: str  # "ml", "oz", "g" or the counted thing ("pads", "masks", ...)


def parse_size(text: object) -> Size | None:
    """Parse one size string. Returns None when it can't be read confidently."""
    if not isinstance(text, str) or not text.strip():
        return None
    s = text.strip()
    mult = 1
    if m := _MULTIPACK.match(s):
        mult = int(m.group(1))
        s = s[m.end() :]

    for pattern, basis, factor in ((_ML, "ml", 1.0), (_G, "g", 1.0), (_OZ, "oz", OZ_TO_ML)):
        if m := pattern.search(s):
            amount = float(m.group(1)) * factor * mult
            return Size(round(amount, 2), "ml", basis) if amount > 0 else None

    if m := _COUNT.search(s):
        n = int(m.group(1)) * mult
        noun = m.group(2).lower().rstrip("s") + "s"
        return Size(float(n), "count", noun) if n > 0 else None
    return None


def size_from_row(size: object, variation_type: object, variation_value: object) -> Size | None:
    """Use ``size``; fall back to ``variation_value`` when the variation is a size."""
    parsed = parse_size(size)
    if parsed is None and isinstance(variation_type, str) and "Size" in variation_type:
        parsed = parse_size(variation_value)
    return parsed
