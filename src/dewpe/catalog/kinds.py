"""One shared list of product kinds for both sources, and which kinds can stand in for which.

Sephora files a niacinamide serum under "Face Serums"; Skinsort calls the same product a
"Facial Treatment". Dupes are therefore looked for in a small group of neighbouring kinds,
and the report card's formulation check still says when the format differs.
"""

from __future__ import annotations

KINDS = (
    "cleanser",
    "makeup remover",
    "toner",
    "essence",
    "serum",
    "treatment",
    "exfoliator",
    "moisturiser",
    "face oil",
    "sunscreen",
    "eye cream",
    "eye mask",
    "mask",
    "sheet mask",
    "lip care",
    "self tanner",
)

# Sephora tertiary (or secondary) category -> kind.
SEPHORA_KINDS = {
    "Face Wash & Cleansers": "cleanser",
    "Face Wipes": "makeup remover",
    "Makeup Removers": "makeup remover",
    "Toners": "toner",
    "Exfoliators": "exfoliator",
    "Facial Peels": "exfoliator",
    "Face Serums": "serum",
    "Blemish & Acne Treatments": "treatment",
    "Moisturizers": "moisturiser",
    "Night Creams": "moisturiser",
    "Decollete & Neck Creams": "moisturiser",
    "BB & CC Creams": "moisturiser",
    "Face Oils": "face oil",
    "Mists & Essences": "essence",
    "Face Sunscreen": "sunscreen",
    "Body Sunscreen": "sunscreen",
    "Sunscreen": "sunscreen",
    "Eye Creams & Treatments": "eye cream",
    "Eye Masks": "eye mask",
    "Face Masks": "mask",
    "Sheet Masks": "sheet mask",
    "Lip Balms & Treatments": "lip care",
    "For Face": "self tanner",
    "For Body": "self tanner",
    "Self Tanners": "self tanner",
    "Cleansers": "cleanser",
}

# Skinsort "type" -> kind. Types not listed (makeup, hair, body, tools...) are dropped.
SKINSORT_KINDS = {
    "Face Cleanser": "cleanser",
    "Makeup Remover": "makeup remover",
    "Toner": "toner",
    "Essence": "essence",
    "Serum": "serum",
    "Facial Treatment": "treatment",
    "Exfoliator": "exfoliator",
    "General Moisturizer": "moisturiser",
    "Day Moisturizer": "moisturiser",
    "Night Moisturizer": "moisturiser",
    "Emulsion": "moisturiser",
    "Oil": "face oil",
    "Sunscreen": "sunscreen",
    "Eye Moisturizer": "eye cream",
    "Eye Mask": "eye mask",
    "Wet Mask": "mask",
    "Overnight Mask": "mask",
    "Sheet Mask": "sheet mask",
    "Lip Moisturizer": "lip care",
    "Lip Mask": "lip care",
    "Tanning": "self tanner",
}

# Kinds a dupe may come from, for an original of each kind.
DUPE_KINDS: dict[str, frozenset[str]] = {
    k: frozenset(v)
    for k, v in {
        "cleanser": {"cleanser", "makeup remover"},
        "makeup remover": {"makeup remover", "cleanser"},
        "toner": {"toner", "essence", "exfoliator"},
        "essence": {"essence", "toner", "serum"},
        "serum": {"serum", "treatment", "essence"},
        "treatment": {"treatment", "serum"},
        "exfoliator": {"exfoliator", "toner", "mask"},
        "moisturiser": {"moisturiser"},
        "face oil": {"face oil"},
        "sunscreen": {"sunscreen", "moisturiser"},
        "eye cream": {"eye cream"},
        "eye mask": {"eye mask"},
        "mask": {"mask", "exfoliator"},
        "sheet mask": {"sheet mask"},
        "lip care": {"lip care"},
        "self tanner": {"self tanner"},
    }.items()
}


def sephora_kind(tertiary: object, secondary: object) -> str | None:
    for cat in (tertiary, secondary):
        if isinstance(cat, str) and cat in SEPHORA_KINDS:
            return SEPHORA_KINDS[cat]
    return None


def dupe_kinds(kind: str) -> frozenset[str]:
    return DUPE_KINDS.get(kind, frozenset({kind}))
