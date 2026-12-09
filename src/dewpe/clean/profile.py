"""What a product *is* beyond its ingredient list: format, base and intended use.

- **Format** (gel, cream, oil, balm, drops...) comes from the product name, which brands use
  to say exactly this. ``"Oil-Free"`` / ``"Oil Control"`` are claims, not formats, and are
  ignored when looking for "oil".
- **Base** (water / oil / silicone) comes from the ingredient list.
- **Concerns** (what it's for) come from Sephora's "Good for: ..." highlight tags plus
  claim words in the name ("acne", "brightening", "firming"...).
"""

from __future__ import annotations

import ast
import re
from collections.abc import Sequence

# Order matters: the first match wins, so specific phrases come before generic words.
FORMAT_PATTERNS: list[tuple[str, str]] = [
    ("sheet mask", r"\bsheet masks?\b"),
    ("pads", r"\bpads?\b"),
    ("patches", r"\bpatch(es)?\b"),
    ("wipes", r"\b(wipes?|cloths?|towelettes?)\b"),
    ("micellar water", r"\bmicellar\b"),
    ("cleansing balm", r"\b(cleansing|melting) balm\b"),
    ("cleansing oil", r"\bcleansing oil\b"),
    ("scrub", r"\b(scrub|polish|exfoliator)\b"),
    ("clay mask", r"\b(clay|mud|kaolin)\b.*\bmask\b|\bmask\b.*\b(clay|mud)\b"),
    ("mask", r"\bmasks?\b|\bmasque\b"),
    ("gel-cream", r"\bgel[- ]?(cream|creme)\b|\bwater[- ]?cream\b"),
    ("drops", r"\bdrops\b"),
    ("mist", r"\b(mist|spray)\b"),
    ("foam", r"\b(foam|foaming|mousse|lather)\b"),
    ("stick", r"\bstick\b"),
    ("powder", r"\bpowder\b"),
    ("jelly", r"\bjelly\b"),
    ("gel", r"\bgel\b"),
    ("balm", r"\b(balm|butter|salve)\b"),
    ("oil", r"\boils?\b"),
    ("serum", r"\b(serum|ampoule|concentrate|booster)\b"),
    ("essence", r"\bessence\b"),
    ("toner", r"\b(toner|tonic|toning|solution|liquid|exfoliant|peel)\b"),
    ("lotion", r"\b(lotion|fluid|emulsion|milk)\b"),
    ("cream", r"\b(cream|creme|crème|moisturi[sz]er)\b"),
]

# Formats that feel similar enough to swap (a partial match, not a fail).
NEAR_FORMATS = {
    frozenset(p)
    for p in [
        ("gel", "gel-cream"),
        ("gel", "jelly"),
        ("gel-cream", "cream"),
        ("gel-cream", "lotion"),
        ("cream", "lotion"),
        ("lotion", "serum"),
        ("serum", "essence"),
        ("serum", "drops"),
        ("essence", "toner"),
        ("toner", "mist"),
        ("gel", "foam"),
        ("cleansing balm", "cleansing oil"),
        ("cream", "balm"),
        ("mask", "clay mask"),
        ("oil", "serum"),
        ("oil", "drops"),
        ("gel", "serum"),
    ]
}

_OIL_CLAIMS = re.compile(
    r"\boil[- ]?(free|control|controlling|absorbing|clearing)\b|\banti[- ]oil\b"
)

OILS_AND_ESTERS = re.compile(
    r"\b(oil|butter|squalane|triglyceride|esters?|palmitate|stearate|benzoate|caprylate|"
    r"isononanoate|neopentanoate|carbonate|adipate|petrolatum|wax|cera|lanolin|olivate|"
    r"isostearate|myristate|polyisobutene|alkanes?|ether)\b"
)
SILICONES = re.compile(r"(dimethicone|siloxane|methicone|isododecane|silsesquioxane)")

# Sephora "Good for:" tags, plus name keywords mapped to the same vocabulary.
CONCERN_KEYWORDS: dict[str, str] = {
    "Acne/Blemishes": r"acne|blemish|breakout|clarif|spot treatment|benzoyl|blackhead",
    "Pores": r"\bpores?\b|pore[- ]",
    "Oiliness": r"oil[- ]?control|matte|mattif|shine|sebum|oil[- ]absorb",
    "Dryness": r"hydrat|moistur|nourish|drench|replenish|quench|dew|thirst|barrier|repair",
    "Dullness/Uneven Texture": (
        r"bright|radian|glow|illuminat|exfoliat|resurfac|polish|peel|aha|dull"
    ),
    "Dark spots": r"dark spot|discolou?ration|pigment|even tone|tone[- ]correct",
    "Anti-Aging": r"anti[- ]?aging|\bage\b|wrinkle|fine lines?|retin|peptide|youth",
    "Loss of firmness": r"firm|\blift|plump|sculpt|tighten|contour",
    "Dark Circles": r"dark circle|de[- ]?puff|puffiness|brighten[- ]?i\b",
    "Redness": r"redness|\bcalm|sooth|sensitive|\bcica\b",
    "Sun protection": r"\bspf\b|sunscreen|sun shield|\buv\b",
    "Tanning": r"\btan\b|tanning|bronz",
    "Makeup removal": r"makeup remover|take the day off|remove makeup|cleansing balm|micellar",
}
_CONCERN_RES = {k: re.compile(v) for k, v in CONCERN_KEYWORDS.items()}


def parse_highlights(raw: object) -> list[str]:
    if not isinstance(raw, str) or not raw.strip():
        return []
    try:
        value = ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        return []
    return [str(v) for v in value] if isinstance(value, (list, tuple)) else []


def detect_format(name: str) -> str | None:
    n = _OIL_CLAIMS.sub(" ", name.lower())
    for fmt, pattern in FORMAT_PATTERNS:
        if re.search(pattern, n):
            return fmt
    return None


def format_match(a: str | None, b: str | None) -> str:
    """'same' / 'near' / 'different' / 'unknown'."""
    if a is None or b is None:
        return "unknown"
    if a == b:
        return "same"
    return "near" if frozenset((a, b)) in NEAR_FORMATS else "different"


def detect_base(ingredients: Sequence[str]) -> str:
    """'water', 'oil' (anhydrous oil/butter/ester), 'silicone' or 'other'."""
    head = list(ingredients[:3])
    if not head:
        return "other"
    if "water" in head or any(re.search(r"\b(juice|water|hydrosol)\b", t) for t in head[:1]):
        return "water"
    if SILICONES.search(head[0]):
        return "silicone"
    if any(OILS_AND_ESTERS.search(t) for t in head[:2]):
        return "oil"
    return "other"


def detect_concerns(name: str, highlights: Sequence[str]) -> list[str]:
    tags = {h.split(":", 1)[1].strip() for h in highlights if h.startswith("Good for:")}
    n = name.lower()
    tags |= {c for c, rx in _CONCERN_RES.items() if rx.search(n)}
    if "SPF" in highlights or "UV Protection" in highlights:
        tags.add("Sun protection")
    return sorted(tags)


def detect_skin_types(highlights: Sequence[str]) -> list[str]:
    """'Best for Oily, Combo, Normal Skin' -> ['combination', 'normal', 'oily']."""
    out: set[str] = set()
    for h in highlights:
        if h.startswith("Best for"):
            for w in re.findall(r"[a-z]+", h.lower()):
                if w in {"oily", "dry", "normal"}:
                    out.add(w)
                elif w in {"combo", "combination"}:
                    out.add("combination")
    return sorted(out)


# Strengths brands put in the name: "4.5% Retinol Serum", "Niacinamide 10% + Zinc 1%".
_STRENGTH_WORDS = {
    "retinoids": r"retinol|retinal|retinaldehyde",
    "niacinamide": r"niacinamide",
    "vitamin_c": r"vitamin c|ascorbic",
    "aha": r"glycolic|lactic|mandelic|aha",
    "bha": r"salicylic|bha",
    "benzoyl_peroxide": r"benzoyl peroxide",
    "azelaic": r"azelaic",
    "tranexamic": r"tranexamic",
    "arbutin": r"arbutin",
    "sulfur": r"sulfur",
}
_PCT = r"(\d+(?:\.\d+)?)\s*%"


def stated_strengths(name: str) -> dict[str, float]:
    """Active strengths stated in the product name, e.g. {'retinoids': 4.5}."""
    n = name.lower()
    out: dict[str, float] = {}
    for group, words in _STRENGTH_WORDS.items():
        m = re.search(rf"{_PCT}\s*(?:{words})\b", n) or re.search(
            rf"\b(?:{words})(?:\s+acid)?\s*{_PCT}", n
        )
        if m:
            out[group] = float(m.group(1))
    return out


def has_oil_free_claim(highlights: Sequence[str], name: str) -> bool:
    return "Oil Free" in highlights or bool(re.search(r"oil[- ]free", name.lower()))
