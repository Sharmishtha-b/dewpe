"""The Skinsort dataset: ~19k products with ingredient lists, from many more brands.

Source: Kaggle, "19000+ Skincare Products Database of Skinsort" (kazireyazulhasan), MIT
licence as labelled by the uploader. Saved as ``data/raw/skinsort_products.csv``.

Columns: brand, name, type, country, ingridients (sic), afterUse. No prices, sizes, photos or
reviews. ``afterUse`` tags are Skinsort's own ingredient-based guesses ("Good For Oily Skin",
"Acne Fighting", "Irritating"...); only the ones that say what a product is *for* are used.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

import pandas as pd

from dewpe.catalog.brands import brand_key
from dewpe.catalog.kinds import SKINSORT_KINDS
from dewpe.clean.ingredients import tokenize
from dewpe.clean.profile import detect_base, detect_concerns, detect_format, has_oil_free_claim
from dewpe.dupes.actives import find_actives, hero_actives
from dewpe.dupes.order import alphabetical_start
from dewpe.io import RAW_DIR
from dewpe.safety.flags import flag_ingredients

SKINSORT_PATH = RAW_DIR / "skinsort_products.csv"
MIN_INGREDIENTS = 3  # shorter lists are usually scrape fragments

# afterUse tag -> the concern vocabulary used for Sephora products (profile.py).
AFTERUSE_CONCERNS = {
    "Acne Fighting": "Acne/Blemishes",
    "Hydrating": "Dryness",
    "Anti-Aging": "Anti-Aging",
    "Dark Spots": "Dark spots",
    "Redness Reducing": "Redness",
    "Reduces Large Pores": "Pores",
    "Skin Texture": "Dullness/Uneven Texture",
}


def product_id(brand: str, name: str) -> str:
    """Stable id across rebuilds: 'S' + 8 hex chars of brand|name."""
    return "S" + hashlib.md5(f"{brand}|{name}".encode()).hexdigest()[:8]


def name_key(name: object) -> str:
    """Loose product-name key for spotting the same product in both sources."""
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"\b\d+(\.\d+)?\s*(ml|oz|fl|g|mg)\b", " ", text)
    return " ".join(re.findall(r"[a-z0-9]+", text))


def _tags(raw: object) -> list[str]:
    return [t.strip() for t in str(raw).split(",") if t.strip()] if isinstance(raw, str) else []


def skin_types_from_tags(tags: list[str]) -> list[str]:
    if "Good For Oily Skin" in tags:
        return ["combination", "oily"]
    if "May Worsen Oily Skin" in tags:
        return ["dry", "normal"]
    return []


def concerns_for(name: str, kind: str, tags: list[str]) -> list[str]:
    out = set(detect_concerns(name, []))
    out |= {AFTERUSE_CONCERNS[t] for t in tags if t in AFTERUSE_CONCERNS}
    if kind == "sunscreen":
        out.add("Sun protection")
    return sorted(out)


def load_skinsort(path=SKINSORT_PATH) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. See README > Data.")
    return pd.read_csv(path, encoding="utf-8")


def build_skinsort(raw: pd.DataFrame, sephora: pd.DataFrame) -> pd.DataFrame:
    """Skincare rows in the catalogue's shape, minus products Sephora already has."""
    df = raw.assign(kind=raw["type"].map(SKINSORT_KINDS)).dropna(subset=["kind", "name", "brand"])
    df = df.assign(
        brand=df["brand"].str.strip(),
        name=df["name"].str.strip(),
        brand_key=df["brand"].map(brand_key),
        name_key=df["name"].map(name_key),
    )
    df = df.drop_duplicates(["brand_key", "name_key"])

    keys = zip(
        sephora["brand_name"].map(brand_key), sephora["product_name"].map(name_key), strict=True
    )
    seen = set(keys)
    df = df[[k not in seen for k in zip(df["brand_key"], df["name_key"], strict=True)]]

    ingredients = df["ingridients"].map(lambda s: tokenize(s) if isinstance(s, str) else [])
    tags = df["afterUse"].map(_tags)
    out = pd.DataFrame(
        {
            "product_id": [product_id(b, n) for b, n in zip(df["brand"], df["name"], strict=True)],
            "product_name": df["name"].to_numpy(),
            "brand_name": df["brand"].to_numpy(),
            "brand_key": df["brand_key"].to_numpy(),
            "kind": df["kind"].to_numpy(),
            "country": df["country"].to_numpy(),
            "ingredients": ingredients.to_numpy(),
        }
    )
    ings = out["ingredients"]
    out["n_ingredients"] = ings.map(len)
    out["safety_flags"] = ings.map(lambda i: sorted(flag_ingredients(i)))
    out["actives"] = ings.map(find_actives)
    out["hero_actives"] = ings.map(hero_actives)
    out["alphabetical_from"] = ings.map(alphabetical_start).astype("Int64")
    out["format"] = out["product_name"].map(detect_format)
    out["base"] = ings.map(detect_base)
    out["concerns"] = [
        concerns_for(n, k, t)
        for n, k, t in zip(out["product_name"], out["kind"], tags.to_numpy(), strict=True)
    ]
    out["skin_types"] = tags.map(skin_types_from_tags).to_numpy()
    out["oil_free"] = out["product_name"].map(lambda n: has_oil_free_claim([], n))
    out["exclusion_reason"] = [
        None if n >= MIN_INGREDIENTS else "no ingredient list" for n in out["n_ingredients"]
    ]
    out["in_dupe_pool"] = out["exclusion_reason"].isna()
    out["source"] = "skinsort"
    return out.reset_index(drop=True)
