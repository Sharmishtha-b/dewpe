"""Safety flags for ingredient lists, and the "safety delta" between an original and a dupe.

Flags are hints for sensitive skin, not verdicts: ingredient lists carry no concentrations.
Rules live in ``safety_lists.yaml`` so they can be reviewed without reading code.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from dewpe.rules import Rule, load_yaml

RULES_PATH = Path(__file__).with_name("safety_lists.yaml")


@lru_cache(maxsize=1)
def load_rules(path: Path = RULES_PATH) -> tuple[Rule, ...]:
    return tuple(Rule.from_spec(spec["id"], spec) for spec in load_yaml(path)["flags"])


def rule_by_id(flag_id: str) -> Rule:
    return next(r for r in load_rules() if r.id == flag_id)


def flag_ingredients(ingredients: list[str]) -> dict[str, list[str]]:
    """{flag_id: [matching ingredients]} for every flag that fires."""
    out = {}
    for rule in load_rules():
        if hits := rule.find(ingredients):
            out[rule.id] = [t for _, t in hits]
    return out


def caution_flags(flags: dict[str, list[str]] | list[str]) -> set[str]:
    return {f for f in flags if rule_by_id(f).meta.get("level") == "caution"}


def safety_delta(original_flags, dupe_flags) -> set[str]:
    """Flags the dupe has that the original doesn't (e.g. the dupe adds fragrance)."""
    return set(dupe_flags) - set(original_flags)


def describe(flag_ids) -> list[str]:
    """Human-readable labels, cautions first."""
    rules = sorted(
        (rule_by_id(f) for f in flag_ids), key=lambda r: r.meta.get("level") != "caution"
    )
    return [r.label for r in rules]
