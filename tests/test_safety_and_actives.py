from dewpe.dupes.actives import find_actives, hero_actives
from dewpe.safety.flags import caution_flags, flag_ingredients, safety_delta


def test_fragrance_and_allergens_flagged():
    flags = flag_ingredients(["water", "glycerin", "fragrance", "linalool"])
    assert flags["fragrance"] == ["fragrance"]
    assert flags["fragrance_allergens"] == ["linalool"]


def test_essential_oils_but_not_carrier_oils():
    assert "essential_oils" in flag_ingredients(["lavandula angustifolia oil"])
    assert "essential_oils" in flag_ingredients(["citrus limon peel oil"])
    assert "essential_oils" not in flag_ingredients(["rosa canina fruit oil"])
    assert "essential_oils" not in flag_ingredients(["citrus limon seed oil"])


def test_drying_alcohol_only_near_top():
    top = ["water", "alcohol denat", "glycerin"]
    tail = ["water", "glycerin", "a", "b", "c", "d", "alcohol denat"]
    assert "drying_alcohol" in flag_ingredients(top)
    assert "drying_alcohol" not in flag_ingredients(tail)
    assert "drying_alcohol" not in flag_ingredients(["cetearyl alcohol"])  # fatty alcohol, fine


def test_safety_delta_and_levels():
    original = flag_ingredients(["water", "retinol"])
    dupe = flag_ingredients(["water", "retinol", "fragrance"])
    added = safety_delta(original, dupe)
    assert added == {"fragrance"}
    assert caution_flags(added) == {"fragrance"}
    assert caution_flags({"pregnancy_retinoid", "sunscreen"}) == set()  # info-level only


def test_actives_grouping_and_hero_window():
    ings = (
        ["water", "glycolic acid", "niacinamide"] + [f"filler {i}" for i in range(20)] + ["retinol"]
    )
    assert set(find_actives(ings)) == {"aha", "niacinamide", "retinoids"}
    assert set(hero_actives(ings)) == {"aha", "niacinamide"}  # retinol at #24 is fairy dust


def test_hyphenated_actives_match_after_normalization():
    assert find_actives(["alphaarbutin"]) == ["arbutin"]
    assert "peptides" in find_actives(["palmitoyl tripeptide-1"])


def test_cooling_agents_and_bare_essential_oils():
    assert "cooling_irritants" in flag_ingredients(["petrolatum", "eucalyptus", "camphor"])
    assert "essential_oils" in flag_ingredients(["lavandula angustifolia"])
    assert flag_ingredients(["chamomilla recutita"]) == {}  # soothing extract, not an oil
    assert "essential_oils" not in flag_ingredients(["citrus aurantium dulcis fruit extract"])
