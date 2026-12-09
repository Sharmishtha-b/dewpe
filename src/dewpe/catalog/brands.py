"""Brand names across sources, and price tiers ($ to $$$$).

Two sources spell brands differently ("Kiehl's Since 1851" vs "Kiehl's", "Eau Thermale Avène"
vs "Avène"), so brands are compared on a normalised key.

Tiers:
- a product with a price gets its tier from that price;
- a product without one (Skinsort) gets its brand's tier: the median Sephora price for brands
  Sephora sells, otherwise the hand-written estimate in ``brand_tiers.yaml``.
"""

from __future__ import annotations

import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import pandas as pd

from dewpe.rules import load_yaml

TIERS_PATH = Path(__file__).with_name("brand_tiers.yaml")
TIER_BOUNDS = (16.0, 35.0, 65.0)  # $ < 16 <= $$ < 35 <= $$$ < 65 <= $$$$
TIER_LABELS = {1: "$", 2: "$$", 3: "$$$", 4: "$$$$"}

# Normalised key -> canonical key, for brands that go by more than one name.
BRAND_ALIASES = {
    "kiehlssince1851": "kiehls",
    "eauthermaleavene": "avene",
    "simpleskincare": "simple",
    "eltamdinc": "eltamd",
    "elfcosmetics": "elf",
    "elf": "elf",
    "loreal": "lorealparis",
    "theinkeylist": "inkeylist",
    "inkeylist": "inkeylist",
    "drjart": "drjart",
    "pixibeauty": "pixi",
    "byoma": "byoma",
    "reneerouleauskincare": "reneerouleau",
    "dearklairs": "klairs",
    "urbanskin": "urbanskinrx",
}


def brand_key(name: object) -> str:
    """'Kiehl's Since 1851' -> 'kiehls'; accents, case and punctuation ignored."""
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    key = re.sub(r"[^a-z0-9]", "", text.lower())
    return BRAND_ALIASES.get(key, key)


def tier_from_price(price: object) -> int | None:
    if price is None or (isinstance(price, float) and math.isnan(price)):
        return None
    return 1 + sum(float(price) >= b for b in TIER_BOUNDS)


@lru_cache(maxsize=1)
def estimated_tiers(path: Path = TIERS_PATH) -> dict[str, int]:
    """Hand-written tiers for brands Sephora doesn't sell, by brand key."""
    return {brand_key(b): int(t) for b, t in load_yaml(path)["tiers"].items()}


def sephora_brand_tiers(products: pd.DataFrame) -> dict[str, int]:
    """Tier of each Sephora brand's median full-size price, by brand key."""
    priced = products.loc[products["price_usd"].notna() & products["in_dupe_pool"]]
    med = priced.groupby(priced["brand_name"].map(brand_key))["price_usd"].median()
    return {k: tier_from_price(v) for k, v in med.items()}


def brand_tier(key: str, sephora_tiers: dict[str, int]) -> tuple[int | None, str | None]:
    """(tier, source) for a brand without an exact product price."""
    if key in sephora_tiers:
        return sephora_tiers[key], "brand median at Sephora"
    if key in estimated_tiers():
        return estimated_tiers()[key], "brand estimate"
    return None, None
