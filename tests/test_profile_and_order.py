import pytest

from dewpe.clean.profile import (
    detect_base,
    detect_concerns,
    detect_format,
    detect_skin_types,
    format_match,
    stated_strengths,
)
from dewpe.dupes.order import alphabetical_start, effective_positions


@pytest.mark.parametrize(
    "name, fmt",
    [
        ("DayWear Matte Oil-Control Anti-Oxidant Moisturizer Gel Creme", "gel-cream"),
        ("Dramatically Different Moisturizing Gel", "gel"),
        ("Oil-Free Moisturizer SPF 30", "cream"),  # "oil-free" is a claim, not a format
        ("Take The Day Off Cleansing Balm Makeup Remover", "cleansing balm"),
        ("100 percent Pure Argan Oil", "oil"),
        ("Self Tanning Bronzing Face Drops", "drops"),
        ("Rare Earth Pore Refining Tonic", "toner"),
        ("Sugar Face Polish Exfoliator", "scrub"),
        ("Glow Peel Pads with AHA + PHA", "pads"),
        ("Vinosource-Hydra Moisturizing Sorbet", None),  # format not stated
    ],
)
def test_detect_format(name, fmt):
    assert detect_format(name) == fmt


def test_format_match():
    assert format_match("gel", "gel") == "same"
    assert format_match("gel", "gel-cream") == "near"
    assert format_match("oil", "cream") == "different"
    assert format_match(None, "cream") == "unknown"


def test_detect_base():
    assert detect_base(["water", "glycerin"]) == "water"
    assert detect_base(["argania spinosa kernel oil"]) == "oil"
    assert detect_base(["ethylhexyl palmitate", "carthamus tinctorius seed oil"]) == "oil"
    assert detect_base(["dimethicone", "isododecane"]) == "silicone"


def test_detect_concerns_from_tags_and_name():
    c = detect_concerns("Pore Clearing Acne Gel SPF 30", ["Good for: Dryness", "Vegan"])
    assert {"Dryness", "Pores", "Acne/Blemishes", "Sun protection"} <= set(c)
    assert "Anti-Aging" not in detect_concerns(
        "Makeup Remover Package", []
    )  # no 'age' in 'package'


def test_detect_skin_types():
    assert detect_skin_types(["Best for Oily, Combo, Normal Skin"]) == [
        "combination",
        "normal",
        "oily",
    ]


@pytest.mark.parametrize(
    "name, expected",
    [
        ("4.5% Retinol Serum", {"retinoids": 4.5}),
        ("Niacinamide 10% + Zinc 1%", {"niacinamide": 10.0}),
        ("Salicylic Acid 2% Exfoliating Blemish Solution", {"bha": 2.0}),
        ("Hydrating Cream", {}),
    ],
)
def test_stated_strengths(name, expected):
    assert stated_strengths(name) == expected


def test_alphabetical_run_detected_after_actives():
    ings = [
        "avobenzone",
        "homosalate",
        "octisalate",
        "aloe",
        "butylene glycol",
        "caprylyl glycol",
        "dimethicone",
        "glycerin",
        "phenoxyethanol",
        "silica",
        "tocopherol",
        "xanthan gum",
    ]
    assert alphabetical_start(ings) == 3
    assert effective_positions(ings)[:5] == [0, 1, 2, 3, 3]


def test_concentration_ordered_list_not_flagged():
    ings = [
        "water",
        "glycerin",
        "niacinamide",
        "butylene glycol",
        "squalane",
        "carbomer",
        "phenoxyethanol",
        "tocopherol",
        "allantoin",
        "xanthan gum",
    ]
    assert alphabetical_start(ings) is None
    assert effective_positions(ings) == list(range(10))
