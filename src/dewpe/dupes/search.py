"""Dupe finder: hard rules to find candidates, a five-check report card to judge them.

**Candidates.** Product B can be a dupe of product A only if it:

1. is the same kind of product, or a close neighbour (a serum vs a "treatment"; see
   ``catalog/kinds.py``; tables without a ``kind`` column use ``category``),
2. is from a different brand (no "same thing, bigger bottle"),
3. is cheaper:
   - both have exact prices in the same unit: it costs at least ``min_savings`` less per unit
     and doesn't cost more at the till;
   - otherwise (a product with no exact price): it sits in a lower price tier ($ to $$$$),
4. doesn't add a caution-level safety flag that A doesn't have (``strict_safety``),
5. shares at least a little of the formula (``min_similarity``, a cheap pre-filter).

**Judging.** Each candidate gets a report card (``scorecard.py``) on overlap, order,
actives, formulation and intended use, and a verdict: dupe / close / nope.

**Match level** (what the site shows):
- ``dupe``: the report card passes everything (a near twin),
- ``close``: same product idea, different execution,
- ``similar``: only with ``similar_min_similarity`` set. A cheaper product of the same kind
  whose formula overlaps but which the report card calls a different product (usually it
  lacks one of the original's key actives). Shown so a search never comes back empty, always
  with the reason it isn't a real dupe.

v0 ranked by ingredient similarity alone. Its similarity bands are kept as
``similarity_band`` for comparison.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from dewpe.catalog.kinds import dupe_kinds
from dewpe.dupes.actives import CANDIDATE_WINDOW, find_actives
from dewpe.dupes.scorecard import SPF_GROUPS, score_pair
from dewpe.dupes.vectorize import build_matrix
from dewpe.safety.flags import caution_flags, describe

VERDICT_RANK = {"dupe": 2, "close": 1, "nope": 0}
MATCH_RANK = {"dupe": 3, "close": 2, "similar": 1}

# v0 similarity bands, kept for comparison with the report card.
DUPE_THRESHOLD = 0.50
CLOSE_THRESHOLD = 0.30


def similarity_band(similarity: float) -> str:
    if similarity >= DUPE_THRESHOLD:
        return "dupe"
    if similarity >= CLOSE_THRESHOLD:
        return "close"
    return "loose"


@dataclass(frozen=True)
class DupeParams:
    k: int = 5
    min_savings: float = 0.40  # dupe unit price <= (1 - min_savings) x original unit price
    # Pre-filter. Below 0.30 matches are "same category, different product", and no labelled
    # pair has been checked there, so the report card isn't trusted below it.
    min_similarity: float = 0.30
    max_candidates: int = 40  # most-similar candidates to grade per product
    require_hero_actives: bool = True
    strict_safety: bool = True
    verdicts: tuple[str, ...] = ("dupe", "close")
    # Set (e.g. 0.20) to also return cheaper "similar" products when real dupes run short.
    similar_min_similarity: float | None = None


def _col(df: pd.DataFrame, name: str, default) -> np.ndarray:
    return df[name].to_numpy() if name in df.columns else np.full(len(df), default, dtype=object)


class DupeFinder:
    def __init__(self, products: pd.DataFrame):
        pool = products.loc[products["in_dupe_pool"]].reset_index(drop=True)
        self.pool = pool
        self.X, self.vocab, idf = build_matrix(pool["ingredients"].tolist())
        self.XT = self.X.T.tocsr()
        self.idf = {t: float(idf[i]) for t, i in self.vocab.items()}
        self._row = {pid: i for i, pid in enumerate(pool["product_id"])}
        kinds = pool["kind"] if "kind" in pool.columns else pool["category"]
        self._kind = kinds.to_numpy()
        self._kind_rows = {k: np.flatnonzero(self._kind == k) for k in pd.unique(self._kind)}
        brands = pool["brand_key"] if "brand_key" in pool.columns else pool["brand_name"]
        self._brand = brands.to_numpy()
        self._unit = _col(pool, "size_unit", None)
        self._unit_price = pd.to_numeric(pool["unit_price"]).to_numpy(dtype=float)
        self._price = pd.to_numeric(pool["price_usd"]).to_numpy(dtype=float)
        tier = pool["tier"] if "tier" in pool.columns else pd.Series(np.nan, index=pool.index)
        self._tier = pd.to_numeric(tier).to_numpy(dtype=float)
        self._cand_actives = [
            set(find_actives(list(ings), CANDIDATE_WINDOW)) for ings in pool["ingredients"]
        ]
        self._flags = [set(f) for f in pool["safety_flags"]]

    def __contains__(self, product_id: str) -> bool:
        return product_id in self._row

    def _sims(self, i: int) -> np.ndarray:
        """Cosine similarity of product i to every pool product."""
        return np.asarray((self.X[i] @ self.XT).todense()).ravel()

    def similarity(self, a: str, b: str) -> float:
        return float(self.X[self._row[a]].multiply(self.X[self._row[b]]).sum())

    def report_card(self, original_id: str, dupe_id: str):
        """Scorecard for any two pool products (no price/category rules applied)."""
        a, b = self.pool.iloc[self._row[original_id]], self.pool.iloc[self._row[dupe_id]]
        return score_pair(a, b, self.idf)

    def _neighbours(self, i: int) -> np.ndarray:
        rows = [self._kind_rows.get(k, []) for k in dupe_kinds(self._kind[i])]
        rows.append(self._kind_rows[self._kind[i]])
        return np.unique(np.concatenate(rows)).astype(int)

    def cheaper(self, i: int, min_savings: float) -> np.ndarray:
        """Boolean mask: which pool products count as cheaper than product i."""
        up, tier = self._unit_price, self._tier
        exact = ~np.isnan(up) & ~np.isnan(up[i]) & (self._unit == self._unit[i])
        by_price = exact & (up <= (1 - min_savings) * up[i]) & (self._price <= self._price[i])
        no_exact = np.isnan(up) | np.isnan(up[i])
        by_tier = no_exact & ~np.isnan(tier) & ~np.isnan(tier[i]) & (tier < tier[i])
        return by_price | by_tier

    def find(self, product_id: str, params: DupeParams = DupeParams()) -> pd.DataFrame:
        """Best dupes for one product (empty frame if none qualify)."""
        i = self._row[product_id]
        sims = self._sims(i)
        floor = params.min_similarity
        if params.similar_min_similarity is not None:
            floor = min(floor, params.similar_min_similarity)
        mask = np.zeros(len(self.pool), dtype=bool)
        mask[self._neighbours(i)] = True
        mask &= (
            (self._brand != self._brand[i]) & (sims >= floor) & self.cheaper(i, params.min_savings)
        )
        mask[i] = False
        heroes = set(self.pool.at[i, "hero_actives"])
        if "Sun protection" not in list(self.pool.at[i, "concerns"]):
            heroes -= SPF_GROUPS  # same rule as the report card's actives check
        orig_flags = self._flags[i]
        a = self.pool.iloc[i]

        rows, graded = [], 0
        for j in np.flatnonzero(mask)[np.argsort(-sims[mask], kind="stable")]:
            if graded == params.max_candidates:
                break
            added = self._flags[j] - orig_flags
            added_caution = caution_flags(added)
            if params.strict_safety and added_caution:
                continue
            real_candidate = sims[j] >= params.min_similarity and (
                not params.require_hero_actives or heroes <= self._cand_actives[j]
            )
            if not real_candidate and params.similar_min_similarity is None:
                continue
            graded += 1
            card = score_pair(a, self.pool.iloc[j], self.idf)
            if real_candidate and card.verdict in params.verdicts:
                match = card.verdict
            elif params.similar_min_similarity is not None:
                match = "similar"
            else:
                continue
            rows.append(self._row_out(i, j, sims[j], card, added, added_caution, match))

        out = pd.DataFrame(rows)
        if out.empty:
            return out
        out["_tier"] = out["match"].map(MATCH_RANK)
        out = out.sort_values(["_tier", "card_score", "similarity"], ascending=False)
        out = out.drop(columns="_tier").head(params.k).reset_index(drop=True)
        out.insert(0, "rank", range(1, len(out) + 1))
        return out

    def find_all(self, params: DupeParams = DupeParams()) -> pd.DataFrame:
        """Dupes for every product in the pool, stacked."""
        frames = [self.find(pid, params) for pid in self.pool["product_id"]]
        frames = [f for f in frames if not f.empty]
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

    def similar(self, product_id: str, k: int = 6, min_similarity: float = 0.25) -> list[tuple]:
        """[(product_id, similarity)] of the most similar same-kind products, any price/brand
        except the product's own."""
        i = self._row[product_id]
        sims = self._sims(i)
        rows = self._neighbours(i)
        rows = rows[(self._brand[rows] != self._brand[i]) & (sims[rows] >= min_similarity)]
        rows = rows[np.argsort(-sims[rows], kind="stable")][:k]
        return [(self.pool.at[j, "product_id"], round(float(sims[j]), 3)) for j in rows]

    def _row_out(self, i, j, sim, card, added, added_caution, match) -> dict:
        a, b = self.pool.iloc[i], self.pool.iloc[j]
        exact = not (np.isnan(self._unit_price[i]) or np.isnan(self._unit_price[j]))
        savings = round(100 * (1 - b["unit_price"] / a["unit_price"]), 1) if exact else None
        return {
            "original_id": a["product_id"],
            "original": f"{a['brand_name']} - {a['product_name']}",
            "original_price": a["price_usd"],
            "original_size": a.get("size"),
            "dupe_id": b["product_id"],
            "dupe": f"{b['brand_name']} - {b['product_name']}",
            "dupe_price": b["price_usd"],
            "dupe_size": b.get("size"),
            "category": self._kind[i],
            "unit": a.get("size_unit"),
            "savings_pct": savings,
            "price_basis": "exact" if exact else "tier",
            "original_tier": None if np.isnan(self._tier[i]) else int(self._tier[i]),
            "dupe_tier": None if np.isnan(self._tier[j]) else int(self._tier[j]),
            "match": match,
            "similarity": round(float(sim), 3),
            "similarity_band": similarity_band(float(sim)),
            **card.as_dict(),
            "report_card": card.summary(),
            "hero_actives": sorted(a["hero_actives"]),
            "safety_added": describe(added_caution),
            "notes": describe((added - added_caution) | ({"sunscreen"} & self._flags[j])),
        }
