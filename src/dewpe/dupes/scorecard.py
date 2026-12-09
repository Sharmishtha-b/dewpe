"""The dupe report card: five checks, each pass / partial / fail / unknown.

1. **Overlap**: how much of each formula is shared. Weighted by position and rarity, so
   sharing the first five ingredients counts far more than sharing water or a trace extract.
2. **Order**: are the shared ingredients in a similar order (≈ similar concentrations)?
   "unknown" when either label lists ingredients alphabetically.
3. **Actives**: same key actives, both ways, at similar positions; for sunscreens, the same
   UV filters.
4. **Formulation**: same format (gel, cream, oil, balm...) and the same kind of base.
5. **Intended use**: the same concerns (Sephora's "Good for" tags + claims in the name).

Verdict:
- **dupe**: every check passes (at most one "unknown": we can't judge what the label hides)
- **nope**: overlap or actives fails (it's a different product)
- **close**: everything else (same product idea, different execution)

Concern tags are marketing-flavoured ("Water Bank" says dryness, "Pore Clearing" says pores,
both are just cleansers), so an intended-use mismatch downgrades to close, never to nope.

Thresholds are set by reasoning and sanity-checked on ``evals/dupes_gold.csv``. With 30
pairs that check is in-sample, so treat agreement numbers as optimistic.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from dewpe.clean.profile import format_match, stated_strengths
from dewpe.dupes.actives import CANDIDATE_WINDOW, active_label, find_actives, load_actives
from dewpe.dupes.order import alphabetical_start, effective_positions
from dewpe.dupes.vectorize import position_weight
from dewpe.safety.flags import rule_by_id

CRITERIA = ("overlap", "order", "actives", "formulation", "intended_use")
CORE = ("overlap", "actives")  # a fail here means "different product"
STATUS_SCORE = {"pass": 1.0, "partial": 0.5, "fail": 0.0, "unknown": 0.5}

# Actives that change how a product behaves (exfoliation, irritation, treatment). A dupe that
# ADDS one of these is a different experience; adding a humectant like hyaluronic acid isn't.
STRONG_ACTIVES = {
    "retinoids",
    "vitamin_c",
    "aha",
    "bha",
    "benzoyl_peroxide",
    "azelaic",
    "sulfur",
    "tranexamic",
    "arbutin",
    "niacinamide",
}
SPF_GROUPS = {"mineral_spf", "chemical_spf"}

# Thresholds (see module docstring).
OVERLAP_PASS, OVERLAP_PARTIAL = 0.55, 0.20
ORDER_PASS, ORDER_PARTIAL = 0.70, 0.30
ORDER_WINDOW = 15  # compare order among the top of the list, where concentration matters
ACTIVE_SLIP = 6  # an active this many places lower in the dupe is probably weaker
USE_PASS = 0.67


@dataclass(frozen=True)
class Check:
    criterion: str
    status: str  # pass / partial / fail / unknown
    value: float | None
    detail: str


@dataclass(frozen=True)
class Scorecard:
    checks: tuple[Check, ...]

    def __getitem__(self, criterion: str) -> Check:
        return next(c for c in self.checks if c.criterion == criterion)

    @property
    def verdict(self) -> str:
        status = {c.criterion: c.status for c in self.checks}
        if any(status[c] == "fail" for c in CORE):
            return "nope"
        unknowns = sum(s == "unknown" for s in status.values())
        if all(s in {"pass", "unknown"} for s in status.values()) and unknowns <= 1:
            return "dupe"
        return "close"

    @property
    def score(self) -> float:
        return float(np.mean([STATUS_SCORE[c.status] for c in self.checks]))

    def summary(self) -> str:
        icon = {"pass": "✅", "partial": "🟡", "fail": "❌", "unknown": "❔"}
        return " ".join(f"{icon[c.status]}{c.criterion}" for c in self.checks)

    def as_dict(self) -> dict:
        out = {"verdict": self.verdict, "card_score": round(self.score, 3)}
        for c in self.checks:
            out[f"{c.criterion}"] = c.status
            out[f"{c.criterion}_why"] = c.detail
        return out


# --- individual checks -------------------------------------------------------------------


def _weights(ings: Sequence[str], idf: Mapping[str, float]) -> dict[str, float]:
    pos = effective_positions(ings)
    return {t: idf.get(t, 1.0) * float(position_weight(p)) for t, p in zip(ings, pos, strict=True)}


def check_overlap(a: Sequence[str], b: Sequence[str], idf: Mapping[str, float]) -> Check:
    wa, wb = _weights(a, idf), _weights(b, idf)
    shared = set(wa) & set(wb)
    cov_a = sum(wa[t] for t in shared) / sum(wa.values())
    cov_b = sum(wb[t] for t in shared) / sum(wb.values())
    value = (cov_a + cov_b) / 2
    status = "pass" if value >= OVERLAP_PASS else "partial" if value >= OVERLAP_PARTIAL else "fail"
    detail = (
        f"{len(shared)} shared ingredient{'' if len(shared) == 1 else 's'}; "
        f"together they make up {cov_a:.0%} of the original's formula "
        f"and {cov_b:.0%} of the dupe's (weighted by position and rarity)"
    )
    return Check("overlap", status, round(value, 3), detail)


def _spearman(positions: Sequence[int]) -> float:
    """Rank correlation between 0..n-1 and ``positions`` (distinct, so no ties)."""
    x = np.arange(len(positions), dtype=float)
    y = np.argsort(np.argsort(positions)).astype(float)
    return float(np.corrcoef(x, y)[0, 1])


def check_order(a: Sequence[str], b: Sequence[str]) -> Check:
    if alphabetical_start(a) is not None or alphabetical_start(b) is not None:
        return Check("order", "unknown", None, "a label lists ingredients alphabetically")
    pos_b = {t: i for i, t in enumerate(b)}
    shared = [t for t in a[:ORDER_WINDOW] if t in pos_b]
    if len(a) == 1 and len(b) == 1:
        return Check(
            "order", "pass" if shared else "fail", 1.0 if shared else 0.0, "single ingredient"
        )
    if len(shared) < 3:
        return Check(
            "order",
            "fail",
            0.0,
            f"only {len(shared)} of the original's top {ORDER_WINDOW} are shared",
        )
    rho = _spearman([pos_b[t] for t in shared])
    status = "pass" if rho >= ORDER_PASS else "partial" if rho >= ORDER_PARTIAL else "fail"
    return Check(
        "order",
        status,
        round(rho, 3),
        f"{len(shared)} of the original's top {ORDER_WINDOW} are shared; order agreement {rho:.2f}",
    )


def _uv_filters(ings: Sequence[str]) -> set[str]:
    sunscreen = rule_by_id("sunscreen")
    mineral = next(r for r in load_actives() if r.id == "mineral_spf")
    return {t for t in ings if sunscreen.matches_token(t) or mineral.matches_token(t)}


def check_actives(
    a: Sequence[str],
    b: Sequence[str],
    heroes_a: Sequence[str],
    heroes_b: Sequence[str],
    a_is_sunscreen: bool = False,
    b_is_sunscreen: bool = False,
    strength_a: Mapping[str, float] | None = None,
    strength_b: Mapping[str, float] | None = None,
) -> Check:
    # Zinc oxide / titanium dioxide in a lip balm or cream are colour or texture, not the
    # product's purpose: UV filters only count as key actives in a sunscreen.
    heroes_a = set(heroes_a) - (set() if a_is_sunscreen else SPF_GROUPS)
    heroes_b = set(heroes_b) - (set() if b_is_sunscreen else SPF_GROUPS)
    missing = heroes_a - set(find_actives(b, CANDIDATE_WINDOW))
    if missing:
        names = ", ".join(active_label(g) for g in sorted(missing))
        return Check("actives", "fail", 0.0, f"dupe is missing {names}")
    if a_is_sunscreen and not b_is_sunscreen:
        return Check("actives", "fail", 0.0, "original has SPF, the dupe doesn't")

    problems, notes = [], []
    strength_a, strength_b = strength_a or {}, strength_b or {}
    for g in sorted(set(strength_a) & set(strength_b)):
        sa, sb = strength_a[g], strength_b[g]
        if max(sa, sb) / max(min(sa, sb), 1e-9) > 1.5:
            problems.append(f"stated {active_label(g)} strength differs ({sa:g}% vs {sb:g}%)")
    added = heroes_b - set(find_actives(a, CANDIDATE_WINDOW))
    if not b_is_sunscreen:
        added -= SPF_GROUPS  # zinc oxide in a toner is an astringent, not sun protection
    if strong := sorted(added & STRONG_ACTIVES):
        problems.append("adds " + ", ".join(active_label(g) for g in strong))
    if mild := sorted(added - STRONG_ACTIVES):
        notes.append("also has " + ", ".join(active_label(g) for g in mild))
    rules = {r.id: r for r in load_actives()}
    for g in sorted(heroes_a - {"mineral_spf", "chemical_spf"}):
        pa, pb = rules[g].find(a)[0][0], rules[g].find(b)[0][0]
        if pb - pa > ACTIVE_SLIP:
            problems.append(f"{active_label(g)} sits lower (#{pb + 1} vs #{pa + 1}), likely weaker")
    fa, fb = _uv_filters(a[:8]), _uv_filters(b[:8])
    if fa and fb and fa != fb:
        problems.append("different UV filters (" + ", ".join(sorted(fa ^ fb)) + ")")

    if problems:
        return Check("actives", "partial", 0.5, "; ".join(problems + notes))
    if not heroes_a:
        detail = "no key actives in the original: it's a base-formula match"
    else:
        names = ", ".join(active_label(g) for g in sorted(heroes_a))
        detail = f"same key actives ({names}) at similar positions"
    return Check("actives", "pass", 1.0, "; ".join([detail, *notes]))


def check_formulation(fmt_a, fmt_b, base_a, base_b, oil_free_a, oil_free_b) -> Check:
    fm = format_match(fmt_a, fmt_b)
    notes = []
    if base_a != base_b and "other" not in (base_a, base_b):
        notes.append(f"{base_a}-based vs {base_b}-based")
    if oil_free_a != oil_free_b:
        notes.append("only one is oil-free")
    fmt_txt = f"{fmt_a or '?'} vs {fmt_b or '?'}"
    if fm == "different":
        return Check(
            "formulation", "fail", 0.0, "; ".join([fmt_txt + " (different formats)", *notes])
        )
    if fm == "same" and not notes:
        return Check("formulation", "pass", 1.0, f"both {fmt_a}, same {base_a} base")
    reason = {"near": "similar formats", "unknown": "format not stated in the name"}.get(
        fm, "same format"
    )
    return Check("formulation", "partial", 0.5, "; ".join([f"{fmt_txt} ({reason})", *notes]))


def check_intended_use(concerns_a, concerns_b, skins_a, skins_b) -> Check:
    ca, cb = set(concerns_a), set(concerns_b)
    if not ca or not cb:
        return Check("intended_use", "unknown", None, "no concern tags or claims on one product")
    shared = ca & cb
    value = len(shared) / min(len(ca), len(cb))
    skin_clash = bool(skins_a) and bool(skins_b) and not (set(skins_a) & set(skins_b))
    detail = f"shared: {', '.join(sorted(shared)) or 'nothing'}"
    if only := sorted(ca - cb):
        detail += f"; original only: {', '.join(only)}"
    if skin_clash:
        detail += f"; made for different skin ({'/'.join(skins_a)} vs {'/'.join(skins_b)})"
    if not shared:
        return Check("intended_use", "fail", 0.0, detail)
    status = "pass" if value >= USE_PASS and not skin_clash else "partial"
    return Check("intended_use", status, round(value, 3), detail)


def _opt(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else x


def score_pair(a: pd.Series, b: pd.Series, idf: Mapping[str, float]) -> Scorecard:
    """Scorecard for original ``a`` vs candidate dupe ``b`` (rows of the products table)."""
    # Parquet hands list columns back as numpy arrays; work with plain lists.
    ia, ib = list(a["ingredients"]), list(b["ingredients"])
    return Scorecard(
        (
            check_overlap(ia, ib, idf),
            check_order(ia, ib),
            check_actives(
                ia,
                ib,
                list(a["hero_actives"]),
                list(b["hero_actives"]),
                a_is_sunscreen="Sun protection" in list(a["concerns"]),
                b_is_sunscreen="Sun protection" in list(b["concerns"]),
                strength_a=stated_strengths(a["product_name"]),
                strength_b=stated_strengths(b["product_name"]),
            ),
            check_formulation(
                _opt(a["format"]),
                _opt(b["format"]),
                a["base"],
                b["base"],
                bool(a["oil_free"]),
                bool(b["oil_free"]),
            ),
            check_intended_use(
                list(a["concerns"]),
                list(b["concerns"]),
                list(a["skin_types"]),
                list(b["skin_types"]),
            ),
        )
    )
