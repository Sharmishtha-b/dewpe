"""Shared ingredient-matching rules used by safety flags and key actives."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from dewpe.clean.ingredients import normalize_token


@dataclass(frozen=True)
class Rule:
    """Matches normalized ingredient tokens. Built from a YAML mapping."""

    id: str
    label: str
    exact: frozenset[str] = frozenset()
    contains: tuple[re.Pattern, ...] = ()
    regex: tuple[re.Pattern, ...] = ()
    max_position: int | None = None
    meta: dict = field(default_factory=dict, compare=False, hash=False)

    @classmethod
    def from_spec(cls, rule_id: str, spec: dict) -> Rule:
        match = spec.get("match", spec)
        norm = [normalize_token(v) for v in match.get("exact", [])]
        contains = [normalize_token(v) for v in match.get("contains", [])]
        return cls(
            id=rule_id,
            label=spec.get("label", rule_id),
            exact=frozenset(v for v in norm if v),
            contains=tuple(re.compile(rf"\b{re.escape(v)}\b") for v in contains if v),
            regex=tuple(re.compile(p) for p in match.get("regex", [])),
            max_position=match.get("max_position"),
            meta={k: v for k, v in spec.items() if k not in {"match", "label", "id"}},
        )

    def matches_token(self, token: str) -> bool:
        return (
            token in self.exact
            or any(p.search(token) for p in self.contains)
            or any(p.search(token) for p in self.regex)
        )

    def find(self, ingredients: list[str]) -> list[tuple[int, str]]:
        """(position, token) for every hit, respecting max_position."""
        limit = len(ingredients) if self.max_position is None else self.max_position
        return [(i, t) for i, t in enumerate(ingredients[:limit]) if self.matches_token(t)]


def load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)
