import pytest

from dewpe.clean.prices import OZ_TO_ML, parse_size, size_from_row


@pytest.mark.parametrize(
    "text, amount, unit, basis",
    [
        ("1.7 oz/ 50 mL", 50.0, "ml", "ml"),
        (".5 oz / 15 mL", 15.0, "ml", "ml"),
        ("1 oz  / 30 mL", 30.0, "ml", "ml"),
        ("1.7 oz/ 48g", 48.0, "ml", "g"),
        ("5 oz/ 14 g", 14.0, "ml", "g"),  # scrape typo in the oz half: metric wins
        ("2 x 1 oz/ 30 ml", 60.0, "ml", "ml"),
        ("30 pads", 30.0, "count", "pads"),
        ("5 sheet masks", 5.0, "count", "masks"),
        ("60 vegan capsules", 60.0, "count", "capsules"),
        ("12 Pack", 12.0, "count", "packs"),
    ],
)
def test_parse_size(text, amount, unit, basis):
    s = parse_size(text)
    assert s is not None
    assert (s.amount, s.unit, s.basis) == (amount, unit, basis)


def test_oz_only_converts_to_ml():
    assert parse_size("1 oz").amount == pytest.approx(OZ_TO_ML, abs=0.01)


@pytest.mark.parametrize("text", [None, "", "Starter Set / Cream", "1.7 / 50", float("nan")])
def test_unparseable_sizes_return_none(text):
    assert parse_size(text) is None


def test_size_falls_back_to_variation_value():
    s = size_from_row(None, "Size", "1 oz/ 30 mL")
    assert s.amount == 30.0
    assert size_from_row(None, "Color", "1 oz/ 30 mL") is None
