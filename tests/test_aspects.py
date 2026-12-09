import numpy as np
import pandas as pd
import pytest

from dewpe.clean.reviews import is_gifted, normalize_text
from dewpe.reviews.aspects import analyze
from dewpe.reviews.summary import Advisor, review_level, wilson


def _calls(text):
    return {h.aspect: h.polarity for h in analyze(normalize_text(text))}


@pytest.mark.parametrize(
    "text, aspect, polarity",
    [
        ("This broke me out terribly.", "breakouts", "neg"),
        ("No breakouts at all.", "breakouts", "pos"),
        ("I was worried it would break me out but it didn’t!", "breakouts", "pos"),
        ("I usually break out from moisturizers, this one didn't.", "breakouts", "pos"),
        ("It left my skin feeling tight and dry.", "hydration", "neg"),
        ("Doesn't leave my skin feeling tight.", "hydration", "pos"),
        ("I don't have any dryness on my face.", "hydration", "pos"),
        ("It reduced my redness within a week.", "irritation", "pos"),
        ("It's non irritating for my skin.", "irritation", "pos"),
        ("Burned like crazy, had to wash it off.", "irritation", "neg"),
        ("Absorbs quickly and isn't greasy at all.", "texture", "pos"),
        ("Love the texture but the scent is way too strong.", "scent", "neg"),
        ("It's fragrance free which I love.", "scent", "pos"),
        ("Pricey but worth every penny.", "value", "pos"),
        ("Good product, but the price is steep.", "value", "neg"),
        ("Keeps my t-zone matte all day.", "oil_control", "pos"),
        ("Made my face super oily by noon.", "oil_control", "neg"),
        ("Most products make oily skin greasy, but not this one.", "oil_control", "pos"),
    ],
)
def test_aspect_polarity(text, aspect, polarity):
    assert _calls(text).get(aspect) == polarity


def test_describing_your_skin_is_not_a_review():
    assert _calls("I have dry, sensitive skin and oily skin friends.") == {}


def test_words_must_start_at_a_word_boundary():
    assert "texture" not in _calls("It reduced my redness within a week.")  # "within" != "thin"
    assert "irritation" not in _calls("It covered everything.")  # "covered" != "red"


def test_gifted_reviews():
    texts = pd.Series(
        [
            "I received this product for free from Influenster.",
            "Gifted by the brand!",
            "I got this as a gift from my mom",
            "Bought it myself, love it.",
            "Got this for free from Influenster but my sister gifted me one too",
        ]
    )
    assert is_gifted(texts).tolist() == [True, True, False, False, True]


def test_review_level_collapses_sentences():
    m = pd.DataFrame(
        {
            "review_id": [1, 1, 2, 2, 3],
            "aspect": ["scent", "scent", "scent", "scent", "scent"],
            "polarity": ["pos", "pos", "pos", "neg", "neutral"],
        }
    )
    got = review_level(m).set_index("review_id")["polarity"].to_dict()
    assert got == {1: "pos", 2: "mixed", 3: "neutral"}


def test_wilson_interval():
    lo, hi = wilson(np.array([8]), np.array([10]))
    assert 0.49 < lo[0] < 0.5 and 0.94 < hi[0] < 0.95


def test_verdict_needs_enough_reviews_and_a_real_gap():
    assert Advisor._verdict(0.9, 5, 0.6)[0].startswith("🤷")
    assert Advisor._verdict(0.95, 400, 0.80)[0].startswith("👍")
    assert Advisor._verdict(0.84, 4000, 0.80)[0].startswith("😐")  # significant but tiny
    assert Advisor._verdict(0.40, 200, 0.60)[0].startswith("👎")
