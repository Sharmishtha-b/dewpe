"""Build ``data/processed/catalog.parquet``: Sephora + Skinsort products in one table.

    python -m dewpe.build            # first: Sephora products and reviews
    python -m dewpe.catalog.build    # then: the combined catalogue

Every row has a ``kind`` (cleanser, serum...), a ``tier`` (1-4 = $ to $$$$) and a ``source``.
Sephora rows keep their exact price, size, rating and reviews; Skinsort rows have none of
those, so their tier comes from their brand (see ``brands.py``).
"""

from __future__ import annotations

import time

import pandas as pd

from dewpe.catalog.brands import brand_key, brand_tier, sephora_brand_tiers, tier_from_price
from dewpe.catalog.kinds import sephora_kind
from dewpe.catalog.skinsort import build_skinsort, load_skinsort
from dewpe.io import PROCESSED_DIR, load_processed


def sephora_rows(products: pd.DataFrame) -> pd.DataFrame:
    """Sephora products with the catalogue's extra columns; non-skincare kinds dropped."""
    df = products.copy()
    df["kind"] = [
        sephora_kind(t, s)
        for t, s in zip(df["tertiary_category"], df["secondary_category"], strict=True)
    ]
    df = df[df["kind"].notna()].copy()
    df["brand_key"] = df["brand_name"].map(brand_key)
    df["tier"] = df["price_usd"].map(tier_from_price).astype("Int64")
    df["tier_source"] = "price"
    df["source"] = "sephora"
    df["country"] = None
    return df


def build_catalog(products: pd.DataFrame, skinsort_raw: pd.DataFrame) -> pd.DataFrame:
    seph = sephora_rows(products)
    extra = build_skinsort(skinsort_raw, seph)
    tiers = sephora_brand_tiers(products)
    looked_up = [brand_tier(k, tiers) for k in extra["brand_key"]]
    extra["tier"] = pd.array([t for t, _ in looked_up], dtype="Int64")
    extra["tier_source"] = [s for _, s in looked_up]
    cat = pd.concat([seph, extra], ignore_index=True)
    assert cat["product_id"].is_unique, "duplicate product ids"
    return cat


def main() -> None:
    t = time.perf_counter()
    cat = build_catalog(load_processed("products"), load_skinsort())
    cat.to_parquet(PROCESSED_DIR / "catalog.parquet", index=False)
    print(f"catalog: {len(cat):,} products ({time.perf_counter() - t:.0f}s)")
    print(cat.groupby("source").agg(n=("product_id", "size"), in_pool=("in_dupe_pool", "sum")))
    print("with a tier:", int(cat["tier"].notna().sum()))
    print(cat.groupby(["source", "tier"], dropna=False).size().unstack(0).to_string())
    print(cat["kind"].value_counts().to_string())


if __name__ == "__main__":
    main()
