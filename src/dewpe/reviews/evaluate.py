"""Hand-labelled check of the aspect rules.

    python -m dewpe.reviews.evaluate sample   # 42 sentences -> evals/aspects_gold.csv
    python -m dewpe.label --task aspects      # label them in the browser, one click each
    python -m dewpe.reviews.evaluate score    # how often the rules agree with you

Each item is one sentence + one aspect. Labels: ``pos`` / ``neg`` / ``neutral`` (no clear
opinion, or both) / ``off`` (the sentence isn't really about that aspect).

The sample is stratified (2 per aspect x predicted polarity) so rare cases get checked, then
results are re-weighted by how common each cell is, so the headline number reflects real data.
The rules were frozen before sampling: don't tune them on these labels, or the score stops
meaning anything (same lesson as the dupe finder's in-sample 90%).
"""

from __future__ import annotations

import argparse
from collections.abc import Callable

import pandas as pd

from dewpe.io import PROCESSED_DIR, PROJECT_ROOT, load_processed
from dewpe.reviews.aspects import NEUTRAL, analyze

GOLD_PATH = PROJECT_ROOT / "evals" / "aspects_gold.csv"
# Second set: a plain random sample of mentions (no strata, no weights), to compare methods.
RANDOM_PATH = PROJECT_ROOT / "evals" / "aspects_gold_random.csv"
LABELS = ("pos", "neg", "neutral", "off")
POLARITIES = ("pos", "neg", "neutral")


def read_gold(path=GOLD_PATH) -> pd.DataFrame:
    return pd.read_csv(path, keep_default_na=False, encoding="utf-8-sig")


def sample_items(
    mentions: pd.DataFrame, reviews: pd.DataFrame, per_cell: int = 2, seed: int = 11
) -> pd.DataFrame:
    m = mentions[mentions.sentence.str.len().between(30, 240)]
    m = m.merge(reviews[["review_id", "product_name", "brand_name"]], on="review_id")
    picked = (
        m.groupby(["aspect", "polarity"], observed=True)
        .sample(n=per_cell, random_state=seed)
        .sample(frac=1, random_state=seed)  # shuffle so the order doesn't give answers away
    )
    return pd.DataFrame(
        {
            "item_id": range(1, len(picked) + 1),
            "label": "",
            "reviewed": "",
            "aspect": picked.aspect.astype(str).values,
            "sentence": picked.sentence.values,
            "product": (picked.brand_name + " - " + picked.product_name).values,
            "review_id": picked.review_id.values,
        }
    )


def sample_random(
    mentions: pd.DataFrame,
    reviews: pd.DataFrame,
    n: int = 150,
    seed: int = 23,
    exclude_reviews: set[int] = frozenset(),
) -> pd.DataFrame:
    """A plain random sample of mentions: reflects the real mix, so no re-weighting needed."""
    m = mentions[mentions.sentence.str.len().between(30, 240)]
    m = m[~m.review_id.isin(exclude_reviews)].drop_duplicates("review_id")
    picked = m.sample(n, random_state=seed).merge(
        reviews[["review_id", "product_name", "brand_name"]], on="review_id"
    )
    return pd.DataFrame(
        {
            "item_id": range(1, len(picked) + 1),
            "label": "",
            "reviewed": "",
            "aspect": picked.aspect.astype(str).values,
            "sentence": picked.sentence.values,
            "product": (picked.brand_name + " - " + picked.product_name).values,
            "review_id": picked.review_id.values,
            "design": "random",
        }
    )


def predict(sentence: str, aspect: str) -> tuple[str, str]:
    """(polarity, cue_type) the rules give this sentence for this aspect."""
    for h in analyze(sentence):
        if h.aspect == aspect:
            return h.polarity, h.cue_type
    return NEUTRAL, "none"


Predictor = Callable[[list[str], list[str]], list[str]]


def score(
    gold: pd.DataFrame,
    mentions: pd.DataFrame,
    reviews: pd.DataFrame,
    models: dict[str, Predictor] | None = None,
) -> dict:
    """Agreement with the human labels for the rules, star ratings, and any ``models``
    (each maps (sentences, aspects) -> polarities). Weights come from the sampling strata,
    i.e. the *rules'* polarity, whatever is being scored."""
    g = gold[gold["label"].isin(LABELS)].copy()
    if g.empty:
        raise ValueError("No labels yet: run `python -m dewpe.label --task aspects`.")
    g[["pred", "cue_type"]] = [predict(s, a) for s, a in zip(g.sentence, g.aspect, strict=True)]
    rating = g.merge(reviews[["review_id", "rating"]], on="review_id", how="left")["rating"]
    g["stars"] = pd.cut(rating.values, [0, 2, 3, 5], labels=["neg", "neutral", "pos"]).astype(str)
    for name, fn in (models or {}).items():
        g[name] = fn(g.sentence.tolist(), g.aspect.tolist())

    if "design" in g and (g["design"] == "random").all():
        g["w"] = 1.0  # a random sample already reflects the real mix
    else:
        # weight = how common this (aspect, rules' polarity) cell is in the full data
        rules_col = "polarity_rules" if "polarity_rules" in mentions else "polarity"
        pop = mentions.groupby(["aspect", rules_col], observed=True).size()
        cell = g.groupby(["aspect", "pred"]).size()
        g["w"] = [pop.get((a, p), 0) / cell[(a, p)] for a, p in zip(g.aspect, g.pred, strict=True)]

    on = g[g["label"] != "off"]
    w_on = on["w"].sum()

    def agree(col: str) -> float:
        return (on["w"] * (on[col] == on.label)).sum() / w_on

    out = {
        "items": g,
        "labelled": len(g),
        "about the aspect (weighted)": g.loc[g.label != "off", "w"].sum() / g["w"].sum(),
        "always 'pos' (weighted)": (on["w"] * (on.label == "pos")).sum() / w_on,
        "star rating agrees (weighted)": agree("stars"),
        "rules agree (weighted)": agree("pred"),
    }
    for name in models or {}:
        out[f"{name} agrees (weighted)"] = agree(name)
    out["rules agree (raw)"] = (on.pred == on.label).mean()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Aspect sentiment eval set")
    ap.add_argument("command", choices=["sample", "score"])
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--models", nargs="*", default=[], help="also score: absa, roberta")
    ap.add_argument("--random", action="store_true", help="use the random set (RANDOM_PATH)")
    ap.add_argument("--n", type=int, default=150)
    args = ap.parse_args()
    path = RANDOM_PATH if args.random else GOLD_PATH
    mentions = load_processed("aspect_mentions")
    reviews = pd.read_parquet(
        PROCESSED_DIR / "reviews.parquet",
        columns=["review_id", "product_name", "brand_name", "rating"],
    )
    if args.command == "sample":
        if path.exists() and not args.force and read_gold(path)["label"].ne("").any():
            raise SystemExit(f"{path} already has labels; use --force to overwrite.")
        if args.random:
            seen = set(read_gold(GOLD_PATH).review_id) if GOLD_PATH.exists() else set()
            items = sample_random(mentions, reviews, n=args.n, exclude_reviews=seen)
        else:
            items = sample_items(mentions, reviews)
        items.to_csv(path, index=False, encoding="utf-8-sig")
        print(f"wrote {len(items)} sentences to {path}")
        return
    models = {}
    for name in args.models:
        from dewpe.reviews.model import MODELS, PolarityModel

        m = PolarityModel(MODELS[name])
        models[name] = lambda s, a, m=m: m.predict(s, a)["polarity"].tolist()
    res = score(read_gold(path), mentions, reviews, models)
    g = res.pop("items")
    for k, v in res.items():
        print(f"{k:32} {v:.0%}" if isinstance(v, float) else f"{k:32} {v}")
    on = g[g.label != "off"]
    for col in ["pred", *models]:
        print(f"\n{'rules' if col == 'pred' else col} vs you (rows = you):")
        print(pd.crosstab(on.label, on[col]).to_string())
    for name in models:
        a = int(((on.pred == on.label) & (on[name] != on.label)).sum())
        b = int(((on[name] == on.label) & (on.pred != on.label)).sum())
        print(f"\nhead to head: rules right & {name} wrong = {a}; {name} right & rules wrong = {b}")
    print("\nagreement by how the rules decided:")
    print(on.assign(ok=on.pred == on.label).groupby("cue_type").ok.agg(["mean", "size"]).round(2))
    print("\n'off' (not about the aspect) by aspect:")
    print(g.assign(off=g.label == "off").groupby("aspect").off.agg(["sum", "size"]).to_string())


if __name__ == "__main__":
    main()
