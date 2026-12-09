"""Precompute everything the website shows into JSON files (no server needed).

    python -m dewpe.catalog.build   # first
    python -m dewpe.web.export      # -> site/data/

Writes:
- ``index.json``: every product as a compact row (search, shop by need, shelf, avoid list).
- ``p/<id>.json``: one product: details, ingredients, dupes, similar products and, for
  Sephora products, what reviewers say by skin type.
- ``rules.json``: ingredient roles, key actives and safety flags, so the ingredient checker
  labels a pasted list with the same rules as the catalogue.
- ``vectors.json``: each product's top ingredients, for "find products like this list" and
  for comparing two products.

Dupes are exported at a low savings bar (10%) so the page can filter them.
"""

from __future__ import annotations

import json
import math
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from dewpe.catalog.brands import TIER_LABELS
from dewpe.catalog.kinds import KINDS
from dewpe.dupes.actives import load_actives
from dewpe.dupes.search import MATCH_RANK, DupeFinder, DupeParams
from dewpe.io import PROJECT_ROOT, load_processed
from dewpe.reviews.summary import MIN_POLAR, SKIN_TYPES, Advisor
from dewpe.safety.flags import caution_flags, describe
from dewpe.web.guide import NEEDS, avoid_tags, avoid_vocab, needs_for, rules_json

SITE_DIR = PROJECT_ROOT / "site"
DATA_DIR = SITE_DIR / "data"
SKINS = ("all", *SKIN_TYPES)
CHECKS = ("overlap", "order", "actives", "formulation", "intended_use")
EXPORT_PARAMS = DupeParams(k=8, min_savings=0.10, max_candidates=30, similar_min_similarity=0.20)
SIMILAR_K = 6
VECTOR_TOP = 30  # ingredients per product shipped for client-side matching
VERDICT_CODE = {"👍": "better", "👎": "worse", "😐": "typical", "🤷": "few"}
QUOTES_PER_SIDE = 2
INDEX_FIELDS = [
    "id", "brand", "name", "kind", "price", "tier", "rating", "reviews",
    "best", "dupes", "avoid", "heroes", "needs", "skins", "src",
]  # fmt: skip


def site_products(products: pd.DataFrame) -> pd.DataFrame:
    """Real skincare products only (no gift sets, tools or wellness), alphabetical."""
    keep = ~products["exclusion_reason"].fillna("").str.startswith("category:")
    return products[keep].sort_values(["brand_name", "product_name"])


def clean(x):
    """JSON-safe: NaN -> None, numpy scalars/arrays -> plain Python."""
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if hasattr(x, "tolist"):
        return clean(x.tolist())
    if x is pd.NA:
        return None
    if isinstance(x, float) and math.isnan(x):
        return None
    return x


def _num(x, digits: int = 2):
    if x is None or x is pd.NA or (isinstance(x, float) and math.isnan(x)):
        return None
    return round(float(x), digits)


def safety(flags) -> dict:
    flags = set(flags)
    cautions = caution_flags(flags)
    return {"cautions": describe(cautions), "info": describe(flags - cautions)}


def tea(advisor: Advisor, pid: str) -> dict:
    """{skin: [{pct, n, base, v, note}, ...]} in aspect order."""
    out = {}
    for skin in SKINS:
        r = advisor.report(pid, skin)
        out[skin] = [
            {
                "pct": row["% positive"],
                "n": int(row["reviews with an opinion"]),
                "base": row["similar products"],
                "v": VERDICT_CODE[row["verdict"][0]],
                "note": row["note"],
            }
            for _, row in r.iterrows()
        ]
    return out


def dupe_entry(d: pd.Series, by_id: pd.DataFrame, teas: dict) -> dict:
    b = by_id.loc[d["dupe_id"]]
    t = teas.get(d["dupe_id"])
    return {
        "id": d["dupe_id"],
        "brand": b["brand_name"],
        "name": b["product_name"],
        "price": _num(b["price_usd"]),
        "size": b["size"],
        "tier": d["dupe_tier"],
        "savings": d["savings_pct"],
        "basis": d["price_basis"],
        "match": d["match"],
        "verdict": d["verdict"],
        "score": d["card_score"],
        "checks": [{"k": c, "s": d[c], "why": d[f"{c}_why"]} for c in CHECKS],
        "adds": list(d["safety_added"]),
        "notes": list(d["notes"]),
        # what reviewers say about the dupe: [pct, n] per aspect, per skin type (Sephora only)
        "reviews": {s: [[a["pct"], a["n"]] for a in t[s]] for s in SKINS} if t else None,
    }


def quotes_by_product(quotes: pd.DataFrame) -> dict:
    """{pid: {skin: {aspect: [{p, s, r, h}, ...]}}}, top QUOTES_PER_SIDE per polarity.

    Only quotes whose star rating agrees with the sentence's polarity (positive: 4-5 stars,
    negative: 1-3), so an obvious misread doesn't end up as a receipt. Positives first."""
    agree = ((quotes["polarity"] == "pos") & (quotes["rating"] >= 4)) | (
        (quotes["polarity"] == "neg") & (quotes["rating"] <= 3)
    )
    quotes = quotes[agree].sort_values(["polarity", "helpful votes"], ascending=[False, False])
    q = quotes.groupby(["product_id", "skin_type", "aspect", "polarity"], sort=False).head(
        QUOTES_PER_SIDE
    )
    q = q[q["skin_type"].isin(SKINS)]
    out: dict = {}
    for row in q.itertuples(index=False):
        out.setdefault(row.product_id, {}).setdefault(row.skin_type, {}).setdefault(
            row.aspect, []
        ).append({"p": row.polarity, "s": row.sentence, "r": int(row.rating), "h": int(row[6])})
    return out


def vectors(catalog: pd.DataFrame, finder: DupeFinder) -> dict:
    """Top ingredients per product as ids into a shared vocabulary, plus each id's IDF."""
    tops = [
        list(ings)[:VECTOR_TOP] if pid in finder else []
        for pid, ings in zip(catalog["product_id"], catalog["ingredients"], strict=True)
    ]
    freq = Counter(t for top in tops for t in top)
    vocab = [t for t, _ in freq.most_common()]
    ids = {t: i for i, t in enumerate(vocab)}
    return {
        "vocab": vocab,
        "idf": [round(finder.idf.get(t, 1.0), 3) for t in vocab],
        "p": [[ids[t] for t in top] for top in tops],
    }


def export(out_dir: Path = DATA_DIR, only: set[str] | None = None) -> None:
    """Write the site data. ``only``: export just these product ids (for tests); their dupes
    are still searched across the whole catalogue."""
    t = time.perf_counter()
    catalog = load_processed("catalog").sort_values(["brand_name", "product_name"])
    catalog = catalog.reset_index(drop=True)
    finder = DupeFinder(catalog)
    advisor = Advisor(products=load_processed("products"))
    by_id = catalog.set_index("product_id")
    quotes = quotes_by_product(load_processed("aspect_quotes"))
    print(f"loaded ({time.perf_counter() - t:.0f}s); exporting {len(catalog):,} products")

    sephora_ids = set(catalog.loc[catalog["source"] == "sephora", "product_id"])
    teas = {pid: tea(advisor, pid) for pid in sephora_ids if only is None or pid in only}
    print(f"skin-type reports done ({time.perf_counter() - t:.0f}s)")
    rows = catalog if only is None else catalog[catalog["product_id"].isin(only)]

    kinds = {k: i for i, k in enumerate(KINDS)}
    avoid = avoid_vocab()
    avoid_ix = {a: i for i, (a, _) in enumerate(avoid)}
    actives = [(r.id, r.label) for r in load_actives()]
    active_ix = {a: i for i, (a, _) in enumerate(actives)}
    need_ix = {n: i for i, n in enumerate(NEEDS)}
    skin_ix = {s: i for i, s in enumerate(SKIN_TYPES)}

    (out_dir / "p").mkdir(parents=True, exist_ok=True)
    for old in (out_dir / "p").glob("*.json"):
        old.unlink()
    index, levels = [], Counter()
    for n, p in enumerate(rows.itertuples(index=False), 1):
        pid = p.product_id
        in_pool = pid in finder
        found = finder.find(pid, EXPORT_PARAMS) if in_pool else pd.DataFrame()
        for d in found["dupe_id"] if len(found) else []:
            if d in sephora_ids and d not in teas:
                teas[d] = tea(advisor, d)
        dupes = [dupe_entry(d, by_id, teas) for _, d in found.iterrows()]
        similar = finder.similar(pid, SIMILAR_K) if in_pool else []
        ings = list(p.ingredients)
        heroes = sorted(p.hero_actives)
        needs = needs_for(list(p.concerns), heroes, p.kind)
        is_seph = p.source == "sephora"
        best = max((MATCH_RANK[d["match"]] for d in dupes), default=0)
        levels[best] += 1
        doc = {
            "id": pid,
            "brand": p.brand_name,
            "name": p.product_name,
            "kind": p.kind,
            "price": _num(p.price_usd),
            "size": p.size if is_seph else None,
            "unit": p.size_unit if is_seph else None,
            "perUnit": _num(p.unit_price, 4),
            "tier": None if pd.isna(p.tier) else int(p.tier),
            "tierSource": p.tier_source,
            "rating": _num(p.rating),
            "reviews": 0 if pd.isna(p.reviews) else int(p.reviews),
            "src": p.source,
            "country": p.country,
            "ingredients": ings,
            "heroes": heroes,
            "needs": needs,
            **safety(p.safety_flags),
            "dupeSearch": in_pool,
            "whyNoSearch": None if in_pool else (p.exclusion_reason or "not searchable"),
            "dupes": dupes,
            "similar": similar,
            "tea": teas.get(pid),
            "quotes": quotes.get(pid, {}),
        }
        (out_dir / "p" / f"{pid}.json").write_text(
            json.dumps(clean(doc), ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
        index.append(
            [
                pid,
                p.brand_name,
                p.product_name,
                kinds[p.kind],
                doc["price"],
                doc["tier"],
                doc["rating"],
                doc["reviews"],
                best,
                len(dupes),
                [avoid_ix[a] for a in avoid_tags(ings, list(p.safety_flags))],
                [active_ix[a] for a in heroes if a in active_ix],
                [need_ix[x] for x in needs],
                [skin_ix[s] for s in p.skin_types if s in skin_ix],
                0 if is_seph else 1,
            ]
        )
        if n % 2000 == 0:
            print(f"  {n:,} products ({time.perf_counter() - t:.0f}s)")

    meta = {
        "fields": INDEX_FIELDS,
        "kinds": list(KINDS),
        "tiers": TIER_LABELS,
        "avoid": [list(a) for a in avoid],
        "actives": [list(a) for a in actives],
        "needs": [[k, v[0]] for k, v in NEEDS.items()],
        "skins": list(SKIN_TYPES),
        "aspects": [[k, v] for k, v in advisor.labels.items()],
        "minPolar": MIN_POLAR,
        "products": index,
    }
    for name, obj in (
        ("index", meta),
        ("rules", rules_json()),
        ("vectors", vectors(catalog, finder)),
    ):
        (out_dir / f"{name}.json").write_text(
            json.dumps(clean(obj), ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
    size = sum(f.stat().st_size for f in out_dir.rglob("*.json")) / 1e6
    names = {0: "none", 1: "similar", 2: "close", 3: "dupe"}
    print("best match per product:", {names[k]: v for k, v in sorted(levels.items())})
    print(f"wrote {len(index):,} product files, {size:.0f} MB ({time.perf_counter() - t:.0f}s)")


if __name__ == "__main__":
    np.seterr(all="ignore")
    export()
