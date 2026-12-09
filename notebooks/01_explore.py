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
# # 01 · Explore: what's actually in the Sephora data ✨
#
# Before finding dupes, let's see what we're working with: which ingredients are everywhere,
# what skincare costs per ml, which "flags" show up, and who's writing the reviews.
#
# > ⚠️ **Data is from March 2023.** Prices and lineups have moved since; treat every dollar
# > figure here as a snapshot, not today's shelf price.
#
# Tables come from `python -m dewpe.build` (see README). All cleaning logic lives in
# `src/dewpe/`, so this notebook only reads and looks.

# %%
import pandas as pd

from dewpe import viz
from dewpe.dupes.actives import active_label
from dewpe.io import PROCESSED_DIR, load_processed
from dewpe.safety.flags import rule_by_id

viz.style()
pd.set_option("display.max_colwidth", 80)

products = load_processed("products")
reviews = pd.read_parquet(
    PROCESSED_DIR / "reviews.parquet",
    columns=["product_id", "rating", "is_recommended", "skin_type", "submission_time"],
)
pool = products[products.in_dupe_pool]
print(f"{len(products):,} skincare products · {len(pool):,} in the dupe pool · {len(reviews):,} reviews")

# %% [markdown]
# ## Who made it into the dupe pool (and who didn't)
# Gift sets, minis, gadgets and supplements aren't single comparable products, and we can't
# compare what we can't measure (no ingredients / unreadable size). Every exclusion has a reason.

# %%
products.exclusion_reason.fillna("✅ in dupe pool").value_counts().to_frame("products")

# %% [markdown]
# ## The most common ingredients
# The usual suspects: water, glycerin and preservatives. This is exactly why the dupe finder
# down-weights common ingredients (IDF): sharing water with another product means nothing.

# %%
top_ings = pool.ingredients.explode().value_counts().head(20)
share = (top_ings / len(pool) * 100).round(1)
viz.hbar(share, "Top 20 ingredients across the dupe pool", "% of products", fmt=".0f")
share.to_frame("% of products")

# %% [markdown]
# ## Hero actives: what products are actually *for*
# An active only counts as a "hero" if it's in the first 15 ingredients (lists run from highest
# to lowest concentration, so #40 is usually a sprinkle).

# %%
heroes = pool.hero_actives.explode().dropna().value_counts()
heroes.index = heroes.index.map(active_label)
viz.hbar(heroes, "Hero actives in the dupe pool", "products", fmt=",")
print(f"{(pool.hero_actives.map(len) == 0).mean():.0%} of products have no hero active at all")
heroes.to_frame("products")

# %% [markdown]
# ## Safety flags
# Flags are heads-ups for sensitive skin, **not** verdicts. Ingredient lists don't give
# concentrations. Rules and sources: `src/dewpe/safety/safety_lists.yaml`.

# %%
flags = pool.safety_flags.explode().dropna().value_counts()
flag_table = pd.DataFrame(
    {
        "label": [rule_by_id(f).label for f in flags.index],
        "level": [rule_by_id(f).meta["level"] for f in flags.index],
        "% of pool": (flags / len(pool) * 100).round(1).values,
    },
    index=flags.index,
)
viz.hbar(flag_table.set_index("label")["% of pool"], "How often each flag fires", "% of products")
any_caution = pool.safety_flags.map(
    lambda fs: any(rule_by_id(f).meta["level"] == "caution" for f in fs)
).mean()
print(f"{any_caution:.0%} of products carry at least one caution-level flag")
flag_table

# %% [markdown]
# ## What skincare costs per 30 ml, by category
# Price per 30 ml (≈ 1 oz) for products sold by volume. The dot is the median and the line
# runs from the 25th to the 75th percentile. Only categories with ≥ 20 products are shown.

# %%
ml = pool[pool.size_unit == "ml"].assign(per_30ml=lambda d: d.unit_price * 30)
cat_stats = (
    ml.groupby("category")["per_30ml"]
    .agg(
        n="size",
        p25=lambda s: s.quantile(0.25),
        median="median",
        p75=lambda s: s.quantile(0.75),
    )
    .query("n >= 20")
    .round(2)
)
viz.dot_range(cat_stats, "Price per 30 ml by category (median, IQR)", "USD per 30 ml")
cat_stats.sort_values("median", ascending=False)

# %% [markdown]
# ## Who's writing the reviews: skin type
# This drives Phase 2 ("what do people with *my* skin type say?").

# %%
skin = reviews.skin_type.astype("object").fillna("not given").value_counts()
skin_share = (skin / len(reviews) * 100).round(1)
viz.hbar(skin_share, "Reviews by reviewer skin type", "% of reviews", fmt=".0f")
skin_share.to_frame("% of reviews")

# %% [markdown]
# ### Is there enough signal per skin type, per product?
# Phase 2 will only report a skin-type view when ≥ 30 reviews back it. How many products clear
# that bar for each skin type?

# %%
per_product = (
    reviews.dropna(subset=["skin_type"])
    .groupby(["product_id", "skin_type"], observed=True)
    .size()
    .unstack(fill_value=0)
)
enough = (per_product >= 30).sum().sort_values(ascending=False).to_frame("products with ≥30 reviews")
enough["share of reviewed products"] = (enough.iloc[:, 0] / len(per_product) * 100).round(1)
enough

# %% [markdown]
# ### Do skin types rate differently?

# %%
(
    reviews.dropna(subset=["skin_type"])
    .groupby("skin_type", observed=True)
    .agg(
        reviews=("rating", "size"),
        avg_rating=("rating", "mean"),
        pct_recommend=("is_recommended", "mean"),
    )
    .assign(avg_rating=lambda d: d.avg_rating.round(2), pct_recommend=lambda d: (d.pct_recommend * 100).round(1))
)

# %%
print("Review dates:", reviews.submission_time.min().date(), "→", reviews.submission_time.max().date())

# %% [markdown]
# ## Takeaways 💅
#
# - **The basics are everywhere.** Water is in 88% of products and glycerin in 78%, followed by
#   a wall of preservatives. Sharing them means nothing, so the dupe finder weights by rarity.
# - **45% of products have no hero active in their top 15 ingredients.** A big slice of skincare
#   is "nice base formula + vibes". For those, the dupe match has to come from the base.
# - **The top heroes are hyaluronic acid (324), niacinamide (225) and vitamin C (195).** These
#   are the categories where dupes are most likely to exist.
# - **54% of products carry at least one caution flag**, almost all fragrance-related (fragrance
#   31%, labelled allergens 31%, essential oils 22%). That's why a dupe that *adds* fragrance
#   isn't called a clean swap.
# - **Eye creams are the priciest per ml by far: median ~$120 per 30 ml vs ~$36 for face
#   moisturizers.** Prime dupe-hunting territory. Cleansers and toners are already cheap
#   (~$6–7 per 30 ml).
# - **Half the reviewers say "combination" skin**, and 10% don't say. Combination still clears
#   30 reviews on 1,599 products, oily on only 868. Phase 2 needs that minimum-n rule.
# - **Average ratings barely differ by skin type overall (4.27–4.31).** The interesting gaps
#   will be per product and per aspect (texture, breakouts), which is exactly Phase 2.
# - Reviews run from 2008 to March 2023, and prices are a March 2023 snapshot.
