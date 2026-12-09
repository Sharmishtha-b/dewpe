# ---
# jupyter:
#   jupytext:
#     formats: ipynb,py:percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %% [markdown]
# # 02 · Dupe finder v0: same glow, smaller price 💸
#
# **The rules.** Product B is a dupe of product A when B:
# 1. is in the **same category** (a serum is not a cleanser dupe),
# 2. is from a **different brand**,
# 3. costs **≥ 40% less per ml** (or per piece) and **isn't pricier at the till**,
# 4. contains **all of A's hero actives** (actives in A's first 15 ingredients),
# 5. **doesn't add a caution flag** A doesn't have (e.g. fragrance), and
# 6. has an ingredient similarity of **≥ 0.30**.
#
# **Similarity** = cosine of position-weighted TF-IDF ingredient vectors (`src/dewpe/dupes/`).
# The top of the list counts most, and common filler counts least.
#
# | similarity | label | meaning |
# |---|---|---|
# | ≥ 0.50 | **dupe** | near-identical formula |
# | 0.30–0.50 | **close** | same idea, different build |
# | < 0.30 | not shown | same category, different product |
#
# These cut-offs are first guesses. `evals/dupes_gold.csv` (hand-labelled) is how we check them.
#
# > ⚠️ Prices are a March 2023 snapshot. Similar ingredients ≠ identical product: concentrations,
# > pH and formulation aren't on the label. Sunscreen matches never imply the same SPF.

# %%
import pandas as pd

from dewpe import viz
from dewpe.dupes.search import CLOSE_THRESHOLD, DUPE_THRESHOLD, DupeFinder, DupeParams
from dewpe.io import PROCESSED_DIR, load_processed

viz.style()
pd.set_option("display.max_colwidth", 70, "display.width", 200)

products = load_processed("products")
finder = DupeFinder(products)
print(f"{len(finder.pool):,} products in the pool · {len(finder.vocab):,} distinct ingredients")

# %% [markdown]
# ## How similar is each product's best cheaper match?
# Every product's best candidate under all the rules *except* the similarity cut-off.
# Most products don't have a near-twin that's 40% cheaper, and the tool should say so
# instead of forcing a bad match.

# %%
loose = finder.find_all(DupeParams(min_similarity=0.0))
best_any = loose[loose["rank"] == 1]
viz.histogram(
    best_any.similarity,
    "Best cheaper match per product",
    "ingredient similarity",
    lines={"close": CLOSE_THRESHOLD, "dupe": DUPE_THRESHOLD},
)
best_any.match.value_counts().rename("products").to_frame()

# %% [markdown]
# ## Coverage with the default rules

# %%
dupes = finder.find_all()
best = dupes[dupes["rank"] == 1]
summary = pd.Series(
    {
        "products in pool": len(finder.pool),
        "with ≥1 cheaper candidate (any similarity)": len(best_any),
        "with a close-or-better match": len(best),
        "with a true dupe (≥ 0.50)": int((best.match == "dupe").sum()),
        "median savings per ml, best match (%)": best.savings_pct.median(),
    }
)
summary.to_frame("value")

# %% [markdown]
# ## The hall of fame: best dupes found

# %%
show = ["original", "original_price", "dupe", "dupe_price", "similarity", "savings_pct",
        "hero_actives", "actives_added", "notes"]
best.sort_values("similarity", ascending=False)[show].head(15).reset_index(drop=True)

# %% [markdown]
# ## Where do matches show up?

# %%
by_cat = (
    finder.pool.groupby("category").size().rename("pool")
    .to_frame()
    .join(best.groupby("category").size().rename("with match"))
    .fillna(0)
    .astype(int)
    .assign(**{"% with match": lambda d: (100 * d["with match"] / d["pool"]).round(1)})
    .query("pool >= 20")
    .sort_values("% with match", ascending=False)
)
viz.hbar(by_cat["% with match"], "Share of products with a close-or-better dupe", "% of products")
by_cat

# %% [markdown]
# ## Deep dive: what a good match looks like
# The first 10 ingredients side by side.

# %%
def side_by_side(original_id: str, dupe_id: str, n: int = 10) -> pd.DataFrame:
    pool = finder.pool.set_index("product_id")

    def column(pid):
        p = pool.loc[pid]
        ings = list(p["ingredients"][:n])
        return f'{p["brand_name"]} (${p["price_usd"]:.0f}, {p["size"]})', ings + [""] * (n - len(ings))

    return pd.DataFrame(dict([column(original_id), column(dupe_id)]), index=range(1, n + 1))


examples = best[best.hero_actives.map(len) > 0].sort_values("similarity", ascending=False).head(2)
for _, row in examples.iterrows():
    print(f"\n{row.original}  →  {row.dupe}   (similarity {row.similarity}, {row.savings_pct}% cheaper per ml)")
    display(side_by_side(row.original_id, row.dupe_id))  # noqa: F821

# %% [markdown]
# ## What does the safety rule actually block?
# The same search with `strict_safety=False`: which "matches" would add a caution flag?

# %%
lenient = finder.find_all(DupeParams(strict_safety=False))
blocked = lenient[lenient.safety_added.map(len) > 0]
print(f"{len(blocked)} candidate matches blocked for adding a caution flag "
      f"({blocked.original_id.nunique()} products affected)")
blocked.safety_added.explode().value_counts().rename("times added").to_frame()

# %%
blocked.sort_values("similarity", ascending=False)[
    ["original", "dupe", "similarity", "savings_pct", "safety_added"]
].head(8).reset_index(drop=True)

# %% [markdown]
# ## Save results
# Written to `data/processed/dupes_v0.parquet` for the eval set and, later, the app.

# %%
dupes.to_parquet(PROCESSED_DIR / "dupes_v0.parquet", index=False)
print(f"saved {len(dupes):,} rows")

# %% [markdown]
# ## What v0 tells us 💅
#
# - **Real dupes are rare, and that's the honest answer.** 1,172 products have *some* cheaper
#   same-category option. Only 131 have a close-or-better one that passes every rule, and only
#   15 have a ≥ 0.50 near-twin. The tool says "no dupe" instead of inventing one.
# - **When there is a match, the savings are big: median ~64% cheaper per ml.**
# - **The hall of fame passes the sniff test.** The same argan oil goes for $7.50 instead of $49,
#   rosehip oils swap for The INKEY List, and Estée Lauder → Clinique is the same parent company.
# - **The safety rule is doing real work.** It blocked 60 matches that would have added
#   essential oils, fragrance allergens, drying alcohol or fragrance. The top one: a 0.80-similar
#   dark-spot serum dupe that adds fragrance.
# - **Cleansers and sunscreens match most often.** Peels, mists and sheet masks don't match at all.
#
# ### Known limitations → v1 ideas
# - **Alphabetical lists.** US "drug" products (sunscreens, BP/salicylic acne treatments) list
#   actives first and then *inactive ingredients alphabetically*, so position ≠ concentration.
#   v0's position weighting over-trusts their order. v1 should detect alphabetical runs and
#   weight them flat.
# - **No concentrations.** "Niacinamide" at 2% and at 10% look the same to us.
# - **Same-parent brands** (Estée Lauder / Clinique) are real but worth labelling as such.
# - **Thresholds are guesses** until `evals/dupes_gold.csv` is labelled.
