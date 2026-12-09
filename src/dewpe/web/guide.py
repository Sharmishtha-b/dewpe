"""Ingredient roles, "needs" and avoid-list tags, shared by the export and the website.

- **Roles** (``ingredient_guide.yaml``): what an ingredient does, in plain words.
- **Needs**: what a product is good for (acne, hydration...), from its key actives and its
  concern tags. Used by "shop by need".
- **Avoid tags**: safety flags plus roles people often avoid (silicones, sulfates...).

``rules_json`` hands all matching rules to the website, so the ingredient checker can label
a pasted ingredient list with exactly the same rules.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from dewpe.clean.ingredients import SYNONYMS
from dewpe.dupes.actives import load_actives
from dewpe.rules import Rule, load_yaml
from dewpe.safety.flags import load_rules

GUIDE_PATH = Path(__file__).with_name("ingredient_guide.yaml")

# need id -> (label, concern tags, key actives). A product meets a need if it has one of the
# concern tags or one of the actives among its first ingredients (hero actives).
NEEDS: dict[str, tuple[str, set[str], set[str]]] = {
    "acne": (
        "Acne and breakouts",
        {"Acne/Blemishes"},
        {"bha", "benzoyl_peroxide", "azelaic", "sulfur"},
    ),
    "hydration": ("Dryness and hydration", {"Dryness"}, {"hyaluronic", "ceramides"}),
    "aging": (
        "Fine lines and firmness",
        {"Anti-Aging", "Loss of firmness"},
        {"retinoids", "peptides", "bakuchiol"},
    ),
    "spots": ("Dark spots", {"Dark spots"}, {"vitamin_c", "tranexamic", "arbutin", "azelaic"}),
    "glow": ("Dullness and texture", {"Dullness/Uneven Texture"}, {"aha", "pha", "vitamin_c"}),
    "redness": ("Redness and sensitivity", {"Redness"}, {"centella", "azelaic"}),
    "pores": ("Pores and oiliness", {"Pores", "Oiliness"}, {"niacinamide", "bha"}),
    "sun": ("Sun protection", {"Sun protection"}, set()),
}
NOT_AVOIDABLE = {"sunscreen"}


@lru_cache(maxsize=1)
def load_roles(path: Path = GUIDE_PATH) -> tuple[Rule, ...]:
    return tuple(Rule.from_spec(spec["id"], spec) for spec in load_yaml(path)["roles"])


def role_of(token: str) -> str | None:
    return next((r.id for r in load_roles() if r.matches_token(token)), None)


def avoid_vocab() -> list[tuple[str, str]]:
    """(id, label) of everything that can go on an avoid list."""
    flags = [(r.id, r.label) for r in load_rules() if r.id not in NOT_AVOIDABLE]
    roles = [(r.id, r.label) for r in load_roles() if r.meta.get("avoid")]
    return flags + roles


def avoid_tags(ingredients: Sequence[str], safety_flags: Sequence[str]) -> list[str]:
    avoidable_roles = {r.id: r for r in load_roles() if r.meta.get("avoid")}
    tags = {f for f in safety_flags if f not in NOT_AVOIDABLE}
    tags |= {
        rid for rid, r in avoidable_roles.items() if any(r.matches_token(t) for t in ingredients)
    }
    return sorted(tags)


def needs_for(concerns: Sequence[str], heroes: Sequence[str], kind: str) -> list[str]:
    concerns, heroes = set(concerns), set(heroes)
    out = [n for n, (_, tags, acts) in NEEDS.items() if concerns & tags or heroes & acts]
    if kind == "sunscreen" and "sun" not in out:
        out.append("sun")
    return out


def _rule_json(r: Rule) -> dict:
    return {
        "id": r.id,
        "label": r.label,
        "exact": sorted(r.exact),
        "re": [p.pattern for p in (*r.contains, *r.regex)],
        "max": r.max_position,
        **{k: v for k, v in r.meta.items() if k in {"what", "why", "level", "avoid"}},
    }


def rules_json() -> dict:
    return {
        "roles": [_rule_json(r) for r in load_roles()],
        "actives": [_rule_json(r) for r in load_actives()],
        "flags": [_rule_json(r) for r in load_rules()],
        "synonyms": SYNONYMS,
    }
