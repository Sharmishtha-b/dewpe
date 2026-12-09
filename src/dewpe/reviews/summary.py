"""What reviewers with each skin type say, per product and aspect.

    python -m dewpe.reviews.summary      # -> data/processed/aspect_summary.parquet

Counting unit is the **review**, not the sentence: a review that says "hydrating" three
times counts once. A review that is both positive and negative about an aspect is "mixed".

Gifted reviews (see ``clean/reviews.py``) are left out by default: they recommend the
product ~10 points more often than everyone else.

Verdicts compare a product with **similar products** (same category, same skin type),
because base rates differ a lot by aspect: people mostly mention breakouts when they happen,
so "50% positive on breakouts" can be good, while "50% positive on hydration" is bad.
"""

from __future__ import annotations

import math
import time

import numpy as np
import pandas as pd

from dewpe.io import PROCESSED_DIR, load_processed
from dewpe.reviews.aspects import aspect_labels

SKIN_TYPES = ("dry", "oily", "combination", "normal")
MIN_POLAR = 15  # fewer positive+negative reviews than this: "not enough to say"
Z = 2.58  # ~99% confidence: many aspects x skin types get tested, so be strict
MIN_GAP = 0.08  # and the difference must be at least 8 points to matter


def wilson(pos: np.ndarray, n: np.ndarray, z: float = 1.96) -> tuple[np.ndarray, np.ndarray]:
    """95% Wilson interval for a proportion (NaN where n == 0)."""
    pos, n = np.asarray(pos, float), np.asarray(n, float)
    with np.errstate(invalid="ignore", divide="ignore"):
        p = pos / n
        denom = 1 + z**2 / n
        centre = (p + z**2 / (2 * n)) / denom
        half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return centre - half, centre + half


def review_level(mentions: pd.DataFrame) -> pd.DataFrame:
    """One polarity per (review, aspect): pos / neg / mixed / neutral."""
    m = mentions[["review_id", "aspect", "polarity"]].copy()
    m["p"], m["n"] = m["polarity"].eq("pos"), m["polarity"].eq("neg")
    g = m.groupby(["review_id", "aspect"], observed=True)[["p", "n"]].any().reset_index()
    g["polarity"] = np.select(
        [g.p & ~g.n, g.n & ~g.p, g.p & g.n], ["pos", "neg", "mixed"], default="neutral"
    )
    return g.drop(columns=["p", "n"])


def summarize(
    mentions: pd.DataFrame, reviews: pd.DataFrame, include_gifted: bool = False
) -> pd.DataFrame:
    """Per product x skin type (incl. 'all') x aspect: counts, % positive, interval."""
    rv = reviews[["review_id", "product_id", "skin_type", "gifted"]]
    if not include_gifted:
        rv = rv[~rv["gifted"]]
    rv = rv.assign(skin_type=rv["skin_type"].astype("string").fillna("unknown"))
    rl = review_level(mentions).merge(rv, on="review_id")

    counts = pd.crosstab([rl["product_id"], rl["skin_type"], rl["aspect"]], rl["polarity"]).reindex(
        columns=["pos", "neg", "mixed", "neutral"], fill_value=0
    )
    total = counts.groupby(level=["product_id", "aspect"]).sum()
    total = total.assign(skin_type="all").set_index("skin_type", append=True)
    total = total.reorder_levels(["product_id", "skin_type", "aspect"])
    out = pd.concat([counts, total]).reset_index()

    n_rev = rv.groupby(["product_id", "skin_type"]).size()
    n_all = rv.groupby("product_id").size()
    n_rev = pd.concat([n_rev, pd.concat({"all": n_all}, names=["skin_type"]).swaplevel()])
    out = out.join(n_rev.rename("n_reviews"), on=["product_id", "skin_type"])

    out["mentions"] = out[["pos", "neg", "mixed", "neutral"]].sum(axis=1)
    out["polar"] = out["pos"] + out["neg"]
    out["share_pos"] = out["pos"] / out["polar"].replace(0, np.nan)
    out["ci_low"], out["ci_high"] = wilson(out["pos"], out["polar"])
    out["mention_rate"] = out["mentions"] / out["n_reviews"]
    return out.sort_values(["product_id", "skin_type", "aspect"]).reset_index(drop=True)


def baselines(summary: pd.DataFrame, products: pd.DataFrame) -> pd.DataFrame:
    """% positive per (category, skin type, aspect), pooling every product's reviews."""
    s = summary.merge(products[["product_id", "category"]], on="product_id")
    b = s.groupby(["category", "skin_type", "aspect"], observed=True)[["pos", "polar"]].sum()
    b["baseline"] = b["pos"] / b["polar"].replace(0, np.nan)
    return b[["baseline"]].reset_index()


def _z_one(p: float, p0: float, n: int) -> float:
    se = math.sqrt(p0 * (1 - p0) / n) if 0 < p0 < 1 and n else 0.0
    return (p - p0) / se if se else 0.0


def _z_two(p1: float, n1: int, p2: float, n2: int) -> float:
    if not n1 or not n2:
        return 0.0
    p = (p1 * n1 + p2 * n2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2)) if 0 < p < 1 else 0.0
    return (p1 - p2) / se if se else 0.0


class Advisor:
    """`Advisor().report(product_id, "oily")`: what oily-skin reviewers say, aspect by aspect."""

    def __init__(
        self,
        summary: pd.DataFrame | None = None,
        products: pd.DataFrame | None = None,
        quotes: pd.DataFrame | None = None,
    ):
        self.products = products if products is not None else load_processed("products")
        self.summary = summary if summary is not None else load_processed("aspect_summary")
        self._quotes = (
            quotes.set_index(["product_id", "skin_type", "aspect"]).sort_index()
            if quotes is not None
            else None
        )
        base = baselines(self.summary, self.products)
        self._base = base.set_index(["category", "skin_type", "aspect"])["baseline"]
        self._cat = self.products.set_index("product_id")["category"]
        self._by = self.summary.set_index(["product_id", "skin_type", "aspect"])
        self.labels = aspect_labels()

    def _row(self, pid: str, skin: str, aspect: str):
        try:
            return self._by.loc[(pid, skin, aspect)]
        except KeyError:
            return None

    def report(self, product_id: str, skin_type: str = "all") -> pd.DataFrame:
        rows = []
        for aspect, label in self.labels.items():
            r = self._row(product_id, skin_type, aspect)
            pos, polar = (int(r["pos"]), int(r["polar"])) if r is not None else (0, 0)
            share = pos / polar if polar else float("nan")
            base = self._base.get((self._cat.get(product_id), skin_type, aspect), float("nan"))
            verdict, note = self._verdict(share, polar, base)
            if skin_type != "all" and polar >= MIN_POLAR:
                note = "; ".join(
                    filter(
                        None, [note, self._contrast(product_id, skin_type, aspect, share, polar)]
                    )
                )
            rows.append(
                {
                    "aspect": label,
                    "verdict": verdict,
                    "% positive": round(100 * share) if polar else None,
                    "reviews with an opinion": polar,
                    "similar products": round(100 * base) if base == base else None,
                    "note": note,
                }
            )
        return pd.DataFrame(rows).set_index("aspect")

    @staticmethod
    def _verdict(share: float, polar: int, base: float) -> tuple[str, str]:
        if polar < MIN_POLAR or base != base:
            return "🤷 too few reviews", ""
        gap = share - base
        if abs(gap) >= MIN_GAP and abs(_z_one(share, base, polar)) >= Z:
            return ("👍 better than similar", "") if gap > 0 else ("👎 worse than similar", "")
        return "😐 typical", ""

    def _contrast(self, pid: str, skin: str, aspect: str, share: float, polar: int) -> str:
        others = [self._row(pid, s, aspect) for s in SKIN_TYPES if s != skin]
        pos = sum(int(o["pos"]) for o in others if o is not None)
        n = sum(int(o["polar"]) for o in others if o is not None)
        if n < MIN_POLAR:
            return ""
        other = pos / n
        if abs(share - other) >= MIN_GAP and abs(_z_two(share, polar, other, n)) >= Z:
            word = "happier" if share > other else "less happy"
            return f"{skin} skin is {word} than other skin types ({share:.0%} vs {other:.0%})"
        return ""

    def quotes(self, product_id: str, skin_type: str, aspect: str, k: int = 2) -> pd.DataFrame:
        """The most-upvoted clear positive and negative sentences, as receipts."""
        if self._quotes is None:
            q = load_processed("aspect_quotes")
            self._quotes = q.set_index(["product_id", "skin_type", "aspect"]).sort_index()
        try:
            q = self._quotes.loc[(product_id, skin_type, aspect)]
        except KeyError:
            return pd.DataFrame(columns=["polarity", "sentence", "rating", "helpful votes"])
        q = q.reset_index(drop=True)
        return pd.concat([q[q.polarity == p].head(k) for p in ("pos", "neg")], ignore_index=True)


def top_quotes(mentions: pd.DataFrame, reviews: pd.DataFrame, k: int = 3) -> pd.DataFrame:
    """Per product x skin type (incl. 'all') x aspect x polarity: the k most-upvoted clear
    sentences (an aspect-specific cue, 30-220 characters, not gifted)."""
    m = mentions[
        (mentions.cue_type == "aspect")
        & mentions.polarity.isin(["pos", "neg"])
        & mentions.sentence.str.len().between(30, 220)
    ][["review_id", "aspect", "polarity", "sentence"]]
    rv = reviews.loc[
        ~reviews.gifted,
        ["review_id", "product_id", "skin_type", "rating", "total_pos_feedback_count"],
    ]
    m = m.merge(rv, on="review_id").rename(columns={"total_pos_feedback_count": "helpful votes"})
    m["skin_type"] = m["skin_type"].astype("string").fillna("unknown")
    m["aspect"], m["polarity"] = m["aspect"].astype(str), m["polarity"].astype(str)
    m = m.sort_values("helpful votes", ascending=False)
    keys = ["product_id", "aspect", "polarity"]
    by_skin = m.groupby([*keys, "skin_type"], sort=False).head(k)
    overall = m.drop_duplicates(["product_id", "aspect", "polarity", "sentence"])
    overall = overall.groupby(keys, sort=False).head(k).assign(skin_type="all")
    cols = ["product_id", "skin_type", "aspect", "polarity", "sentence", "rating", "helpful votes"]
    return pd.concat([by_skin, overall])[cols].reset_index(drop=True)


def main() -> None:
    t = time.perf_counter()
    mentions = load_processed("aspect_mentions")
    reviews = pd.read_parquet(
        PROCESSED_DIR / "reviews.parquet",
        columns=[
            "review_id",
            "product_id",
            "skin_type",
            "gifted",
            "rating",
            "total_pos_feedback_count",
        ],
    )
    summary = summarize(mentions, reviews)
    summary.to_parquet(PROCESSED_DIR / "aspect_summary.parquet", index=False)
    quotes = top_quotes(mentions, reviews)
    quotes.to_parquet(PROCESSED_DIR / "aspect_quotes.parquet", index=False)
    print(f"{len(summary):,} summary rows, {len(quotes):,} quotes ({time.perf_counter() - t:.0f}s)")


if __name__ == "__main__":
    main()
