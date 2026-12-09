import pandas as pd

from dewpe.dupes.actives import hero_actives
from dewpe.dupes.scorecard import (
    check_actives,
    check_formulation,
    check_intended_use,
    check_order,
    check_overlap,
    score_pair,
)

IDF = {}  # unknown ingredients get weight 1.0, fine for these tests
BASE = [
    "water",
    "glycerin",
    "niacinamide",
    "butylene glycol",
    "squalane",
    "carbomer",
    "phenoxyethanol",
]


def _row(name, ings, fmt="serum", base="water", concerns=("Pores",), skins=(), oil_free=False):
    return pd.Series(
        {
            "product_name": name,
            "ingredients": ings,
            "hero_actives": hero_actives(ings),
            "format": fmt,
            "base": base,
            "concerns": list(concerns),
            "skin_types": list(skins),
            "oil_free": oil_free,
        }
    )


def test_identical_products_are_a_dupe():
    card = score_pair(_row("A", BASE), _row("B", BASE), IDF)
    assert card.verdict == "dupe"
    assert card.score == 1.0


def test_overlap_and_order():
    assert check_overlap(BASE, BASE, IDF).status == "pass"
    common_water = {"water": 0.1}  # realistic: water is in ~90% of products, so low IDF
    assert check_overlap(BASE, ["water", "x", "y", "z"], common_water).status == "fail"
    assert check_order(BASE, list(reversed(BASE))).status == "fail"


def test_missing_active_is_a_nope():
    other = ["water", "glycerin", "butylene glycol", "squalane", "carbomer", "phenoxyethanol"]
    card = score_pair(_row("A", BASE), _row("B", other), IDF)
    assert card["actives"].status == "fail"
    assert card.verdict == "nope"


def test_adding_a_strong_active_is_partial_but_humectant_is_fine():
    with_aha = BASE + ["glycolic acid"]
    with_aha.insert(3, with_aha.pop())  # glycolic acid high in the list
    c = check_actives(BASE, with_aha, hero_actives(BASE), hero_actives(with_aha))
    assert c.status == "partial" and "AHAs" in c.detail
    with_ha = BASE[:3] + ["sodium hyaluronate"] + BASE[3:]
    assert check_actives(BASE, with_ha, hero_actives(BASE), hero_actives(with_ha)).status == "pass"


def test_spf_original_needs_spf_dupe():
    c = check_actives(BASE, BASE, [], [], a_is_sunscreen=True, b_is_sunscreen=False)
    assert c.status == "fail"


def test_stated_strength_difference_is_flagged():
    c = check_actives(
        BASE,
        BASE,
        hero_actives(BASE),
        hero_actives(BASE),
        strength_a={"niacinamide": 10.0},
        strength_b={"niacinamide": 2.0},
    )
    assert c.status == "partial" and "10% vs 2%" in c.detail


def test_formulation():
    assert check_formulation("gel", "gel", "water", "water", False, False).status == "pass"
    assert check_formulation("gel", "gel-cream", "water", "water", False, False).status == "partial"
    assert check_formulation("oil", "cream", "oil", "water", False, False).status == "fail"


def test_intended_use():
    assert check_intended_use(["Pores"], ["Pores", "Oiliness"], [], []).status == "pass"
    assert check_intended_use(["Pores", "Dryness", "Redness"], ["Pores"], [], []).status == "pass"
    assert check_intended_use(["Pores"], ["Dryness"], [], []).status == "fail"
    assert check_intended_use([], ["Dryness"], [], []).status == "unknown"
    assert check_intended_use(["Dryness"], ["Dryness"], ["dry"], ["oily"]).status == "partial"


def test_intended_use_mismatch_downgrades_to_close_not_nope():
    card = score_pair(
        _row("A", BASE, concerns=["Pores"]), _row("B", BASE, concerns=["Dryness"]), IDF
    )
    assert card["intended_use"].status == "fail"
    assert card.verdict == "close"
