"""Build processed tables from the raw CSVs.

    python -m dewpe.build              # products + reviews
    python -m dewpe.build --skip-reviews

Writes ``data/processed/products.parquet`` (skincare only, cleaned, flagged) and
``data/processed/reviews.parquet`` (all reviews, typed). Notebooks and the app read these.
"""

from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

from dewpe.clean.ingredients import parse_ingredients
from dewpe.clean.prices import size_from_row
from dewpe.clean.profile import (
    detect_base,
    detect_concerns,
    detect_format,
    detect_skin_types,
    has_oil_free_claim,
    parse_highlights,
)
from dewpe.clean.reviews import is_gifted, normalize_text
from dewpe.dupes.actives import find_actives, hero_actives
from dewpe.dupes.order import alphabetical_start
from dewpe.io import PROCESSED_DIR, load_products, load_reviews
from dewpe.safety.flags import flag_ingredients

# Not single, comparable products: sets, minis (duplicates of full sizes), devices, supplements.
EXCLUDED_SECONDARY = {
    "Value & Gift Sets",
    "Mini Size",
    "High Tech Tools",
    "Wellness",
    "Shop by Concern",
}
EXCLUDED_TERTIARY = {
    "Facial Rollers",
    "Facial Cleansing Brushes",
    "Teeth Whitening",
    "Hair Removal",
    "Beauty Supplements",
    "Holistic Wellness",
    "Blotting Papers",
}

PRODUCT_COLUMNS = [
    "product_id",
    "product_name",
    "brand_id",
    "brand_name",
    "loves_count",
    "rating",
    "reviews",
    "size",
    "price_usd",
    "sale_price_usd",
    "secondary_category",
    "tertiary_category",
    "limited_edition",
    "new",
    "online_only",
    "out_of_stock",
    "sephora_exclusive",
]


def _exclusion_reason(row: pd.Series) -> str | None:
    if row.secondary_category in EXCLUDED_SECONDARY:
        return f"category: {row.secondary_category}"
    if row.tertiary_category in EXCLUDED_TERTIARY:
        return f"category: {row.tertiary_category}"
    if row.product_name.lower().startswith("mini "):
        return "mini size"
    if not row.ingredients:
        return "no ingredient list"
    if row.is_kit:
        return "multi-product kit"
    if pd.isna(row.unit_price):
        return "size not parseable"
    return None


def build_products() -> pd.DataFrame:
    raw = load_products()
    df = raw.loc[raw.primary_category == "Skincare"].copy()

    parsed = df["ingredients"].map(parse_ingredients)
    highlights = df["highlights"].map(parse_highlights)
    sizes = [
        size_from_row(s, vt, vv)
        for s, vt, vv in zip(df["size"], df["variation_type"], df["variation_value"], strict=True)
    ]

    df = df[PRODUCT_COLUMNS].copy()
    df["category"] = df["tertiary_category"].fillna(df["secondary_category"])
    df["ingredients"] = [p.ingredients for p in parsed]
    df["n_ingredients"] = df["ingredients"].map(len)
    df["is_kit"] = [p.is_kit for p in parsed]
    df["size_amount"] = [s.amount if s else None for s in sizes]
    df["size_unit"] = [s.unit if s else None for s in sizes]
    df["size_basis"] = [s.basis if s else None for s in sizes]
    df["unit_price"] = df["price_usd"] / df["size_amount"]
    df["safety_flags"] = df["ingredients"].map(lambda ings: sorted(flag_ingredients(ings)))
    df["actives"] = df["ingredients"].map(find_actives)
    df["hero_actives"] = df["ingredients"].map(hero_actives)
    df["alphabetical_from"] = df["ingredients"].map(alphabetical_start).astype("Int64")
    df["highlights"] = highlights.values
    df["format"] = df["product_name"].map(detect_format)
    df["base"] = df["ingredients"].map(detect_base)
    df["concerns"] = [
        detect_concerns(n, h) for n, h in zip(df["product_name"], highlights, strict=True)
    ]
    df["skin_types"] = highlights.map(detect_skin_types).values
    df["oil_free"] = [
        has_oil_free_claim(h, n) for h, n in zip(highlights, df["product_name"], strict=True)
    ]
    df["exclusion_reason"] = df.apply(_exclusion_reason, axis=1)
    df["in_dupe_pool"] = df["exclusion_reason"].isna()
    return df.reset_index(drop=True)


def build_reviews() -> pd.DataFrame:
    df = load_reviews().rename(columns={"price_usd": "product_price_usd"})
    df.insert(0, "review_id", np.arange(len(df), dtype="int64"))
    df["review_text"] = df["review_text"].map(normalize_text)
    df["review_title"] = df["review_title"].map(normalize_text)
    df["gifted"] = is_gifted(df["review_text"])
    return df


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--skip-reviews", action="store_true")
    args = ap.parse_args()
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    t = time.perf_counter()
    products = build_products()
    products.to_parquet(PROCESSED_DIR / "products.parquet", index=False)
    print(
        f"products: {len(products):,} skincare rows, {products.in_dupe_pool.sum():,} in dupe pool "
        f"({time.perf_counter() - t:.1f}s)"
    )
    print(products.exclusion_reason.value_counts().to_string())

    if not args.skip_reviews:
        t = time.perf_counter()
        reviews = build_reviews()
        reviews.to_parquet(PROCESSED_DIR / "reviews.parquet", index=False)
        print(f"reviews: {len(reviews):,} rows ({time.perf_counter() - t:.1f}s)")


if __name__ == "__main__":
    main()
