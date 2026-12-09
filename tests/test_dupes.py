import numpy as np
import pandas as pd
import pytest

from dewpe.dupes.actives import hero_actives
from dewpe.dupes.search import DupeFinder, DupeParams
from dewpe.dupes.vectorize import build_matrix
from dewpe.safety.flags import flag_ingredients


def _product(pid, brand, price, ml, ings, category="Face Serums"):
    return {
        "product_id": pid,
        "product_name": pid,
        "brand_name": brand,
        "price_usd": price,
        "size": f"{ml} mL",
        "size_unit": "ml",
        "unit_price": price / ml,
        "category": category,
        "ingredients": ings,
        "safety_flags": sorted(flag_ingredients(ings)),
        "hero_actives": hero_actives(ings),
        "format": "serum",
        "base": "water",
        "concerns": ["Pores"],
        "skin_types": [],
        "oil_free": False,
        "in_dupe_pool": True,
    }


BASE = ["water", "niacinamide", "glycerin", "zinc pca", "pentylene glycol"]


@pytest.fixture
def products():
    return pd.DataFrame(
        [
            _product("orig", "Luxe", 60, 30, BASE),
            _product("twin", "Budget", 10, 30, BASE),  # perfect, cheap
            _product("same_brand", "Luxe", 10, 30, BASE),  # same brand
            _product("pricey", "Other", 50, 30, BASE),  # not 40% cheaper
            _product("scented", "Cheapo", 10, 30, BASE + ["fragrance"]),  # adds fragrance
            _product(
                "no_active", "Basic", 10, 30, ["water", "glycerin", "zinc pca", "pentylene glycol"]
            ),
            _product("cleanser", "Budget2", 10, 30, BASE, category="Face Wash & Cleansers"),
            _product("bulk", "Bulk", 70, 300, BASE),  # cheaper/ml, pricier upfront
        ]
    )


def test_vectors_are_unit_length_and_position_weighted():
    X, vocab, _ = build_matrix([["a", "b", "c"], ["c", "b", "a"], ["a", "b", "c"]])
    assert np.allclose(np.asarray((X.multiply(X)).sum(axis=1)).ravel(), 1.0)
    sim = (X @ X.T).toarray()
    assert sim[0, 2] == pytest.approx(1.0)
    assert sim[0, 1] < 1.0  # same ingredients, different order -> not identical


def test_finder_applies_all_rules(products):
    out = DupeFinder(products).find("orig", DupeParams(min_similarity=0.0))
    assert out["dupe_id"].tolist()[0] == "twin"
    assert out.iloc[0]["similarity"] == pytest.approx(1.0)
    excluded = {"same_brand", "pricey", "scented", "no_active", "cleanser", "bulk"}
    assert excluded.isdisjoint(out["dupe_id"])


def test_non_strict_safety_shows_flagged_dupe(products):
    out = DupeFinder(products).find("orig", DupeParams(min_similarity=0.0, strict_safety=False))
    scented = out.set_index("dupe_id").loc["scented"]
    assert scented["safety_added"] == ["Added fragrance"]


def test_results_carry_a_report_card(products):
    out = DupeFinder(products).find("orig", DupeParams(min_similarity=0.0))
    twin = out.set_index("dupe_id").loc["twin"]
    assert twin["verdict"] == "dupe"
    assert twin["report_card"].count("✅") == 5
