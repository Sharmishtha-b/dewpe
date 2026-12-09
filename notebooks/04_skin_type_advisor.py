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
# # 04 · What your skin type actually says 💬
#
# Phase 2: read 1.09M Sephora reviews and answer *"what do people with **my** skin type say
# about this product?"* across seven aspects: **hydration, texture & feel, breakouts,
# irritation, scent, oil control, value**.
#
# **How it works** (`src/dewpe/reviews/`):
# 1. Split each review into sentences and clauses (on "but", "however", …).
# 2. Spot aspects with hand-written phrase rules (`aspects.yaml`), e.g. *"broke me out"* →
#    breakouts, negative. Negation flips a cue (*"didn't break me out"*), worries only count
#    if they're settled (*"I was worried it would… but it didn't"*), and "I have oily skin"
#    is a description, not a review.
# 3. Collapse to one opinion per review per aspect, then count by product × skin type.
# 4. Compare with **similar products** (same category, same skin type), because base rates
#    differ: people mostly mention breakouts when they happen.
#
# Why rules and not a model? 1M reviews run in ~80 seconds on a laptop, every call can be
# explained, and the hand-labelled sentences at the end say how far to trust it.
#
# > ⚠️ Reviews are opinions from March 2023 and earlier. Gifted reviews are left out (see below).

# %%
import pandas as pd

from dewpe import viz
from dewpe.io import PROCESSED_DIR, load_processed
from dewpe.reviews.aspects import aspect_labels
from dewpe.reviews.summary import SKIN_TYPES, Advisor

viz.style()
pd.set_option("display.max_colwidth", 120, "display.width", 220)

reviews = pd.read_parquet(
    PROCESSED_DIR / "reviews.parquet",
    columns=["review_id", "product_id", "skin_type", "gifted", "rating", "is_recommended"],
)
mentions = load_processed("aspect_mentions")
summary = load_processed("aspect_summary")
products = load_processed("products")
labels = aspect_labels()

# %% [markdown]
# ## Who's reviewing?
# Half of reviewers say they have combination skin; 1 in 10 don't say.

# %%
skin = reviews["skin_type"].astype("string").fillna("not stated").value_counts()
viz.hbar(100 * skin / skin.sum(), "Reviewers by skin type", "% of reviews", fmt=".0f")
(100 * skin / skin.sum()).round(1).to_frame("% of reviews")

# %% [markdown]
# ### Gifted reviews are rosier
# Sephora's data has no "incentivized" flag, but gifted reviewers usually say so
# ("I received this for free from Influenster"). They recommend the product noticeably more
# often, so they're **left out** of everything below.

# %%
reviews.groupby("gifted").agg(
    reviews=("rating", "size"),
    mean_stars=("rating", "mean"),
    recommended_pct=("is_recommended", lambda s: 100 * s.mean()),
).round(2).rename(index={False: "paid for it", True: "gifted"})

# %% [markdown]
# ## What do people talk about?
# Share of (non-gifted) reviews that mention each aspect at all.

# %%
honest = reviews.loc[~reviews.gifted, ["review_id", "skin_type"]]
m = mentions[mentions.review_id.isin(honest.review_id)]
per_review = m.drop_duplicates(["review_id", "aspect"]).merge(honest, on="review_id")
rate = per_review.aspect.value_counts() / len(honest) * 100
rate.index = rate.index.map(labels)
viz.hbar(rate, "Share of reviews mentioning each aspect", "% of reviews", fmt=".0f")
rate.round(1).to_frame("% of reviews")

# %% [markdown]
# ### …and it depends on your skin
# Mention rate by skin type. Oily skin talks about oil control ~3× as much as dry skin;
# dry skin talks hydration most.

# %%
known = honest[honest.skin_type.isin(SKIN_TYPES)]
n_by_skin = known.skin_type.value_counts()
mention_by_skin = (
    per_review[per_review.skin_type.isin(SKIN_TYPES)]
    .groupby(["aspect", "skin_type"], observed=True)
    .size()
    .unstack()
    .div(n_by_skin)
    .mul(100)
    .round(1)
)
mention_by_skin.index = mention_by_skin.index.map(labels)
mention_by_skin[list(SKIN_TYPES)]

# %% [markdown]
# ## When they mention it, are they happy?
# % positive among reviews with a clear opinion (positive or negative), by skin type.

# %%
pooled = summary[summary.skin_type.isin(SKIN_TYPES)].groupby(["aspect", "skin_type"])[
    ["pos", "polar"]
].sum()
happy = (100 * pooled.pos / pooled.polar).unstack().round(1)
happy.index = happy.index.map(labels)
happy[list(SKIN_TYPES)]

# %% [markdown]
# Breakouts and irritation sit far below the rest. That's not because products are bad at
# them: people mostly write about breakouts *when they happen*. This is why the advisor
# compares each product with similar products instead of using a fixed bar.
#
# ## How sure are the rules?
# How each mention got its polarity. "aspect" = a specific phrase ("broke me out"); "generic"
# = only general words ("love", "disappointed") in a clause that mentions the aspect;
# "none" = mentioned with no opinion.

# %%
how = mentions.cue_type.value_counts(normalize=True).mul(100).round(1)
how.to_frame("% of mentions")

# %% [markdown]
# ## The advisor
# `Advisor().report(product_id, skin_type)`: one row per aspect, with a verdict vs similar
# products. 👍/👎 need **15+ opinions, an 8-point gap, and 99% confidence**. Otherwise
# "typical" or "too few reviews". Skin-type differences within the product go in `note`.

# %%
advisor = Advisor(summary=summary, products=products)
pname = products.set_index("product_id")


def show(pid: str, skin_type: str) -> pd.DataFrame:
    p = pname.loc[pid]
    print(f"{p.brand_name} - {p.product_name}  ·  {skin_type} skin  ·  {p.category}")
    return advisor.report(pid, skin_type)


popular = summary[summary.skin_type == "all"].groupby("product_id").n_reviews.first()
aqua_bomb = pname.index[pname.product_name.str.contains("Aqua Bomb")][0]
show(aqua_bomb, "oily")

# %%
show(aqua_bomb, "dry")

# %% [markdown]
# ### Receipts 🧾
# Every verdict can show the most-upvoted sentences behind it.

# %%
advisor.quotes(aqua_bomb, "oily", "texture")

# %% [markdown]
# ## Where skin types disagree most
# For popular products: aspects where one skin type is clearly happier or less happy than the
# others (same tests as the advisor: 15+ opinions, ≥ 8 points, 99% confidence).

# %%
rows = []
for pid in popular[popular >= 500].index:
    for skin in SKIN_TYPES:
        rep = advisor.report(pid, skin)
        for aspect, r in rep[rep.note.str.contains("skin is")].iterrows():
            rows.append(
                {
                    "product": f"{pname.at[pid, 'brand_name']} - {pname.at[pid, 'product_name']}",
                    "skin type": skin,
                    "aspect": aspect,
                    "note": r.note,
                    "opinions": r["reviews with an opinion"],
                }
            )
splits = pd.DataFrame(rows)
print(f"{len(splits)} skin-type splits across {splits['product'].nunique()} popular products")
splits.groupby(["aspect", "skin type"]).size().unstack(fill_value=0)

# %%
splits.sort_values("opinions", ascending=False).head(12).reset_index(drop=True)

# %% [markdown]
# ## Do the Phase 1 dupes hold up in reviews?
# The three pairs that passed all five report-card checks, judged by reviewers instead of
# ingredient lists.

# %%
dupes = pd.read_parquet(PROCESSED_DIR / "dupes_v1.parquet")
real = dupes[(dupes["rank"] == 1) & (dupes.verdict == "dupe")]
for r in real.itertuples():
    a = advisor.report(r.original_id, "all")
    b = advisor.report(r.dupe_id, "all")
    print(f"\n{r.original}  vs  {r.dupe}")
    display(  # noqa: F821
        pd.DataFrame(
            {
                "original % pos": a["% positive"],
                "original n": a["reviews with an opinion"],
                "dupe % pos": b["% positive"],
                "dupe n": b["reviews with an opinion"],
                "dupe verdict": b["verdict"],
            }
        )
    )

# %% [markdown]
# ## Takeaways
#
# - **Skin type changes *what* people talk about more than *how happy* they are.** Oily-skin
#   reviewers mention oil control 2.6× as often as dry-skin reviewers (17% vs 6.5%) and
#   breakouts 1.8× as often (26% vs 15%). Pooled across products, % positive per aspect is
#   within ~3 points across skin types.
# - **Within single products, splits are real but not everywhere.** 105 clear skin-type
#   splits across 89 popular products, e.g. The Ordinary Hyaluronic Acid 2% + B5 (dry skin
#   27% happy with the texture vs 37% for others) and Drunk Elephant Protini (dry skin 74%
#   happy with hydration vs 83%). With ~2,500 comparisons, a handful of these will be flukes
#   even at 99% confidence.
# - **Most popular products come out "typical".** The bar for 👍/👎 is strict on purpose.
# - **Reviews catch what ingredient lists can't.** The argan oil "dupe" (100% argan oil, same
#   as the original) is rated much worse on scent (41% vs 78% positive) and feel (57% vs 80%).
#   Same INCI name ≠ same product: refining, freshness and packaging matter.
# - **Gifted reviews recommend 92% vs 82%**, so they're excluded.
#
# ## How well do the rules agree with a human?
# 42 sentences (2 per aspect × predicted polarity), labelled blind with
# `python -m dewpe.label --task aspects`, scored with `python -m dewpe.reviews.evaluate score`.
# The rules were frozen before sampling.

# %%
from dewpe.reviews.evaluate import read_gold, score  # noqa: E402

gold = read_gold()
if gold["label"].isin(["pos", "neg", "neutral", "off"]).sum() == 0:
    print("Not labelled yet: run `python -m dewpe.label --task aspects`.")
else:
    res = score(gold, mentions, pd.read_parquet(PROCESSED_DIR / "reviews.parquet", columns=["review_id", "rating"]))
    items = res.pop("items")
    display(pd.Series(res).to_frame("value"))  # noqa: F821
    on = items[items.label != "off"]
    display(pd.crosstab(on.label, on.pred, rownames=["you"], colnames=["rules"]))  # noqa: F821
