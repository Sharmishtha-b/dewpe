import pandas as pd
import pytest

from dewpe.catalog.brands import brand_key, brand_tier, estimated_tiers, tier_from_price
from dewpe.catalog.kinds import DUPE_KINDS, KINDS, SKINSORT_KINDS, dupe_kinds, sephora_kind
from dewpe.catalog.skinsort import build_skinsort, name_key, product_id, skin_types_from_tags
from dewpe.dupes.actives import hero_actives
from dewpe.dupes.search import DupeFinder, DupeParams
from dewpe.safety.flags import flag_ingredients
from dewpe.web.guide import avoid_tags, avoid_vocab, needs_for, role_of


def test_brand_keys_ignore_spelling_and_aliases():
    assert brand_key("Kiehl's Since 1851") == brand_key("Kiehl's") == "kiehls"
    assert brand_key("Eau Thermale Avène") == brand_key("Avene")
    assert brand_key("The INKEY List") == brand_key("The Inkey List")


def test_tiers_from_price_and_brand():
    assert [tier_from_price(x) for x in (8, 16, 34.99, 35, 80)] == [1, 2, 2, 3, 4]
    assert tier_from_price(float("nan")) is None
    assert estimated_tiers()[brand_key("CeraVe")] == 1
    assert brand_tier("tatcha", {"tatcha": 4}) == (4, "brand median at Sephora")
    assert brand_tier("cerave", {}) == (1, "brand estimate")
    assert brand_tier("unknownbrandxyz", {}) == (None, None)


def test_kinds_cover_every_mapping():
    assert set(SKINSORT_KINDS.values()) <= set(KINDS)
    assert set(DUPE_KINDS) == set(KINDS)
    assert all(k in v for k, v in DUPE_KINDS.items())  # a kind can always dupe itself
    assert "treatment" in dupe_kinds("serum")
    assert sephora_kind("Face Serums", "Treatments") == "serum"
    assert sephora_kind(None, "Value & Gift Sets") is None


def test_skinsort_helpers():
    assert product_id("CeraVe", "Cleanser") == product_id("CeraVe", "Cleanser")
    assert product_id("CeraVe", "Cleanser") != product_id("CeraVe", "Cleanser 2")
    assert name_key("Soy Face Cleanser 150 ml") == name_key("soy face cleanser")
    assert skin_types_from_tags(["Good For Oily Skin"]) == ["combination", "oily"]
    assert skin_types_from_tags(["Irritating"]) == []


def test_build_skinsort_drops_products_sephora_has():
    raw = pd.DataFrame(
        {
            "brand": ["fresh", "CeraVe", "CeraVe"],
            "name": ["Soy Hydrating Gentle Face Cleanser", "Hydrating Cleanser", "Hair Gel"],
            "type": ["Face Cleanser", "Face Cleanser", "Other Haircare"],
            "country": ["US"] * 3,
            "ingridients": ["Water, Glycerin, Coco-Glucoside"] * 3,
            "afterUse": ["Hydrating"] * 3,
        }
    )
    seph = pd.DataFrame(
        {"brand_name": ["fresh"], "product_name": ["Soy Hydrating Gentle Face Cleanser"]}
    )
    out = build_skinsort(raw, seph)
    assert out["product_name"].tolist() == ["Hydrating Cleanser"]  # dup + haircare dropped
    row = out.iloc[0]
    assert row["kind"] == "cleanser" and row["source"] == "skinsort"
    assert list(row["ingredients"])[:2] == ["water", "glycerin"]
    assert "Dryness" in row["concerns"]


def _product(pid, brand, ings, price=None, ml=None, tier=None, kind="serum"):
    return {
        "product_id": pid,
        "product_name": pid,
        "brand_name": brand,
        "price_usd": price,
        "size": None,
        "size_unit": "ml" if ml else None,
        "unit_price": price / ml if price and ml else float("nan"),
        "tier": tier,
        "kind": kind,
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


NIA = ["water", "niacinamide", "glycerin", "zinc pca", "pentylene glycol"]


@pytest.fixture
def mixed():
    return pd.DataFrame(
        [
            _product("orig", "Luxe", NIA, price=60, ml=30, tier=4),
            _product("budget", "Cheapo", NIA, tier=1),  # no exact price, cheaper tier
            _product("same_tier", "Mid", NIA, tier=4),  # not cheaper
            _product("unknown", "Mystery", NIA, tier=None),  # price unknown: never a dupe
            _product(
                "plain", "Basic", ["water", "glycerin", "zinc pca", "pentylene glycol"], tier=1
            ),
            _product("treat", "Other", NIA, tier=2, kind="treatment"),  # neighbouring kind
        ]
    )


def test_tier_rule_when_a_price_is_missing(mixed):
    out = DupeFinder(mixed).find("orig", DupeParams(min_similarity=0.0))
    assert set(out["dupe_id"]) == {"budget", "treat"}
    assert set(out["price_basis"]) == {"tier"}


def test_similar_matches_fill_in_with_a_reason(mixed):
    strict = DupeFinder(mixed).find("orig", DupeParams(min_similarity=0.0))
    assert "plain" not in set(strict["dupe_id"])  # lacks niacinamide
    loose = DupeFinder(mixed).find(
        "orig", DupeParams(min_similarity=0.0, similar_min_similarity=0.0)
    )
    plain = loose.set_index("dupe_id").loc["plain"]
    assert plain["match"] == "similar" and "missing Niacinamide" in plain["actives_why"]
    assert loose["match"].tolist()[-1] == "similar"  # real dupes rank first


def test_similar_any_price(mixed):
    ids = [pid for pid, _ in DupeFinder(mixed).similar("orig", k=10, min_similarity=0.0)]
    assert "same_tier" in ids and "unknown" in ids and "orig" not in ids


def test_ingredient_guide():
    assert role_of("glycerin") == "humectant"
    assert role_of("dimethicone") == "silicone"
    assert role_of("cetearyl alcohol") == "fatty_alcohol"
    assert role_of("camellia sinensis leaf extract") == "soothing"
    assert role_of("rosa canina fruit oil") == "emollient"
    ids = {a for a, _ in avoid_vocab()}
    assert {"fragrance", "silicone", "sulfate"} <= ids and "sunscreen" not in ids
    assert avoid_tags(["water", "dimethicone"], ["fragrance", "sunscreen"]) == [
        "fragrance",
        "silicone",
    ]


def test_needs_from_actives_and_concerns():
    assert needs_for([], ["bha"], "serum") == ["acne", "pores"]
    assert needs_for(["Dryness"], [], "moisturiser") == ["hydration"]
    assert needs_for([], [], "sunscreen") == ["sun"]
