"""Key-active detection. Groups live in ``actives.yaml``."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from dewpe.rules import Rule, load_yaml

ACTIVES_PATH = Path(__file__).with_name("actives.yaml")

# Ingredients are listed by concentration, so an active at position 40 is usually a token
# amount ("fairy dusting"). Only actives in the first HERO_WINDOW positions define what a
# product is for; a dupe has a bit more slack (CANDIDATE_WINDOW) to carry the same active.
HERO_WINDOW = 15
CANDIDATE_WINDOW = 20


@lru_cache(maxsize=1)
def load_actives(path: Path = ACTIVES_PATH) -> tuple[Rule, ...]:
    return tuple(Rule.from_spec(k, v) for k, v in load_yaml(path)["actives"].items())


def active_label(group: str) -> str:
    return next(r.label for r in load_actives() if r.id == group)


def find_actives(ingredients: list[str], window: int | None = None) -> list[str]:
    """Active groups present within the first ``window`` ingredients (all if None)."""
    head = ingredients if window is None else ingredients[:window]
    return [r.id for r in load_actives() if r.find(head)]


def hero_actives(ingredients: list[str]) -> list[str]:
    return find_actives(ingredients, HERO_WINDOW)
