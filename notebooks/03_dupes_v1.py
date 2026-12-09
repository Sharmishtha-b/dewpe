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
# # 03 · Dupe finder v1: the dupe report card 📝
#
# v0 ranked matches by ingredient-list similarity alone, and hand-labelling showed that isn't
# enough: only **3 of the 15** pairs it called "dupe" really were. A dupe has to match on
# five things:
#
# | check | question | how it's measured |
# |---|---|---|
# | **overlap** | How much of the formula is shared? | share of each formula (weighted by position and rarity) found in the other |
# | **order** | Are shared ingredients at similar concentrations? | order agreement (Spearman) among the original's top 15; *unknown* for alphabetical labels |
# | **actives** | Do the actives do the same job? | same key actives both ways at similar positions, same UV filters, same stated % |
# | **formulation** | Same texture / format? | format from the name (gel, cream, oil, balm, drops…) + water/oil/silicone base |
# | **intended use** | Same problem solved? | Sephora "Good for" tags + claims in the name |
#
# **Verdict:** ✅ **dupe** = every check passes (≤ 1 unknown). ❌ **nope** = overlap or actives fails.
# 🟡 **close** = everything in between, with the reasons spelled out.
#
# v1 also fixes what labelling exposed: alphabetical sunscreen labels, ingredient name
# variants (`oat kernel flour` = `avena sativa kernel flour`), and safety gaps (camphor,
# menthol, essential oils listed without the word "oil").
#
# > ⚠️ Prices are a March 2023 snapshot. Similar formula ≠ identical product. SPF is never inferred.

# %%
import pandas as pd

from dewpe import viz
from dewpe.dupes.evaluate import compare, read_gold
from dewpe.dupes.search import DupeFinder
from dewpe.io import PROCESSED_DIR, load_processed

viz.style()
pd.set_option("display.max_colwidth", 90, "display.width", 220)

products = load_processed("products")
finder = DupeFinder(products)

# %% [markdown]
# ## Does it agree with human labels?
# These are the 30 hand-labelled pairs from v0. The baseline always answers the most common
# label ("close").
#
# > **In-sample warning:** v1's thresholds were tuned while looking at these pairs, so these
# > numbers are optimistic. A fresh batch labelled *blind* is the real test
# > (`python -m dewpe.dupes.evaluate sample`).

# %%
table, labelled = compare(read_gold(), finder)
table

# %%
pd.crosstab(labelled["label"], labelled["v1"], rownames=["human"], colnames=["v1"])

# %% [markdown]
# ## Across the whole catalogue

# %%
dupes = finder.find_all()
best = dupes[dupes["rank"] == 1]
pd.Series(
    {
        "products in pool": len(finder.pool),
        "with a close-or-better match": len(best),
        "with a true dupe (all 5 checks)": int((best.verdict == "dupe").sum()),
        "median savings per ml, best match (%)": best.savings_pct.median(),
    }
).to_frame("value")

# %% [markdown]
# ## The real dupes ✅
# The only pairs that pass all five checks.

# %%
real = best[best.verdict == "dupe"].sort_values("card_score", ascending=False)
real[["original", "original_price", "dupe", "dupe_price", "savings_pct", "report_card"]]


# %%
def report_card(original_id: str, dupe_id: str) -> pd.DataFrame:
    card = finder.report_card(original_id, dupe_id)
    icon = {"pass": "✅", "partial": "🟡", "fail": "❌", "unknown": "❔"}
    return pd.DataFrame(
        [(c.criterion, f"{icon[c.status]} {c.status}", c.detail) for c in card.checks],
        columns=["check", "result", "why"],
    ).set_index("check")


for _, row in real.iterrows():
    print(f"\n{row.original}  →  {row.dupe}  ({row.savings_pct}% cheaper per ml)")
    display(report_card(row.original_id, row.dupe_id))  # noqa: F821

# %% [markdown]
# ## "So close": what stops the rest from being dupes?
# For every product's best close match: which checks didn't pass?

# %%
checks = ["overlap", "order", "actives", "formulation", "intended_use"]
close = best[best.verdict == "close"]
blockers = pd.Series({c: (close[c] != "pass").mean() * 100 for c in checks}).round(1)
viz.hbar(blockers, "What keeps close matches from being dupes", "% of close matches not passing")
blockers.to_frame("% not passing")

# %% [markdown]
# The nearest misses, ranked by report-card score:

# %%
close.sort_values(["card_score", "similarity"], ascending=False)[
    ["original", "dupe", "savings_pct", "report_card"]
].head(10).reset_index(drop=True)

# %% [markdown]
# ### One near miss, up close
# Estée Lauder DayWear Matte vs Clinique Dramatically Different Gel (the pair the labelling
# downgraded from "dupe" to "close").

# %%
pool = finder.pool.set_index("product_id")
ids = {
    name: pool.index[pool.product_name.str.startswith(name)][0]
    for name in ("DayWear Matte", "Dramatically Different Moisturizing Gel")
}
report_card(ids["DayWear Matte"], ids["Dramatically Different Moisturizing Gel"])

# %% [markdown]
# ## v0 vs v1 on the same products
# How v0's similarity bands map onto v1's verdicts, for matches both versions return.

# %%
pd.crosstab(dupes["similarity_band"], dupes["verdict"], rownames=["v0 band"], colnames=["v1 verdict"])

# %% [markdown]
# ## Save
# `data/processed/dupes_v1.parquet` feeds the eval sampler and, later, the app.

# %%
dupes.to_parquet(PROCESSED_DIR / "dupes_v1.parquet", index=False)
print(f"saved {len(dupes):,} rows")
