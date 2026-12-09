"""Hand-labelled evaluation for the dupe finder.

    python -m dewpe.dupes.evaluate score     # v0 similarity bands vs the human labels
    python -m dewpe.dupes.evaluate compare   # v0 vs v1 report card on the labelled pairs
    python -m dewpe.dupes.evaluate sample    # new unlabelled batch from v1 (held-out check)
    python -m dewpe.label --task pairs       # label that batch in the browser, one click each
    python -m dewpe.dupes.evaluate compare --batch   # score v1 on the blind batch

Each row's ``label`` is one of ``dupe`` / ``close`` / ``nope`` (rubric in evals/README.md).
Labels may start as suggestions (with a ``why``); a human confirms or corrects each one and
puts ``y`` in ``reviewed``. Scores report how many labels are human-reviewed, because an
unreviewed label is the tool's author grading their own work.

Caveat: v1's thresholds were tuned while looking at ``dupes_gold.csv``, so ``compare`` on
that file is in-sample. A fresh batch (``sample``) labelled *before* looking at v1's verdicts
is the honest test.
"""

from __future__ import annotations

import argparse

import pandas as pd

from dewpe.io import PROCESSED_DIR, PROJECT_ROOT, load_processed

EVALS_DIR = PROJECT_ROOT / "evals"
GOLD_PATH = EVALS_DIR / "dupes_gold.csv"
BATCH_PATH = EVALS_DIR / "dupes_gold_batch2.csv"
LABELS = ("dupe", "close", "nope")


def _join(xs) -> str:
    return "; ".join(map(str, xs))


def _is_reviewed(col: pd.Series) -> pd.Series:
    return col.astype(str).str.strip().str.lower().isin({"y", "yes", "x", "1", "true"})


def read_gold(path=GOLD_PATH) -> pd.DataFrame:
    return pd.read_csv(path, keep_default_na=False, encoding="utf-8-sig")


# --- sampling -----------------------------------------------------------------------------


def sample_pairs(
    dupes: pd.DataFrame,
    products: pd.DataFrame,
    n: int = 30,
    seed: int = 7,
    exclude: set[tuple[str, str]] = frozenset(),
) -> pd.DataFrame:
    """Rank-1 matches, half from the strongest verdict, spread across categories.

    Uses v1's ``verdict`` column when present, else v0's ``match`` band. Verdicts are NOT
    written to the file, so the labeller isn't anchored by them.
    """
    col = "verdict" if "verdict" in dupes else "match"
    best = dupes[dupes["rank"] == 1]
    best = best[
        [(o, d) not in exclude for o, d in zip(best.original_id, best.dupe_id, strict=True)]
    ]
    top = best[best[col] == "dupe"].sample(frac=1, random_state=seed).head(n // 2)
    rest = best[best[col] != "dupe"].sample(frac=1, random_state=seed)
    rest = rest.assign(_k=rest.groupby("category").cumcount()).sort_values("_k")
    picked = pd.concat([top, rest.head(n - len(top)).drop(columns="_k")])
    picked = picked.sample(frac=1, random_state=seed)  # don't leak the verdict via row order

    ings = products.set_index("product_id")["ingredients"]
    return pd.DataFrame(
        {
            "pair_id": range(1, len(picked) + 1),
            "label": "",
            "reviewed": "",
            "why": "",
            "notes": "",
            "original": picked.original.values,
            "dupe": picked.dupe.values,
            "category": picked.category.values,
            "similarity": picked.similarity.values,
            "savings_pct": picked.savings_pct.values,
            "original_price": picked.original_price.values,
            "dupe_price": picked.dupe_price.values,
            "hero_actives": picked.hero_actives.map(_join).values,
            "original_top10": [_join(list(ings[i])[:10]) for i in picked.original_id],
            "dupe_top10": [_join(list(ings[i])[:10]) for i in picked.dupe_id],
            "original_id": picked.original_id.values,
            "dupe_id": picked.dupe_id.values,
        }
    )


# --- scoring ------------------------------------------------------------------------------


def score(gold: pd.DataFrame) -> pd.DataFrame:
    """v0: per similarity band, how many labelled/reviewed and judged dupe/close."""
    g = gold[gold["label"].isin(LABELS)].copy()
    if g.empty:
        raise ValueError("No labelled rows yet: fill the `label` column with dupe/close/nope.")
    g["_reviewed"] = _is_reviewed(g["reviewed"]) if "reviewed" in g else True
    return g.groupby("match").agg(
        labelled=("label", "size"),
        reviewed=("_reviewed", "sum"),
        pct_dupe=("label", lambda s: round(100 * (s == "dupe").mean(), 1)),
        pct_dupe_or_close=("label", lambda s: round(100 * s.isin(["dupe", "close"]).mean(), 1)),
    )


def v1_verdicts(gold: pd.DataFrame, finder) -> pd.Series:
    """v1's call on each labelled pair: report-card verdict, or 'nope' if the safety rule
    would block it (the finder never shows a dupe that adds a caution flag)."""
    from dewpe.safety.flags import caution_flags

    pool = finder.pool.set_index("product_id")
    out = []
    for o, d in zip(gold.original_id, gold.dupe_id, strict=True):
        added = set(pool.at[d, "safety_flags"]) - set(pool.at[o, "safety_flags"])
        out.append("nope" if caution_flags(added) else finder.report_card(o, d).verdict)
    return pd.Series(out, index=gold.index)


def metrics(human: pd.Series, predicted: pd.Series) -> dict:
    called_dupe = predicted == "dupe"
    is_dupe = human == "dupe"
    return {
        "accuracy": round((human == predicted).mean(), 3),
        "dupe precision": f"{int((called_dupe & is_dupe).sum())}/{int(called_dupe.sum())}",
        "dupe recall": f"{int((called_dupe & is_dupe).sum())}/{int(is_dupe.sum())}",
        "nope caught": f"{int(((predicted == 'nope') & (human == 'nope')).sum())}"
        f"/{int((human == 'nope').sum())}",
    }


def compare(gold: pd.DataFrame, finder) -> tuple[pd.DataFrame, pd.DataFrame]:
    g = gold[gold["label"].isin(LABELS)].copy()
    if "match" in g:
        g["v0"] = g["match"]
    else:  # blind batches hide the band; rebuild it from similarity
        from dewpe.dupes.search import similarity_band

        g["v0"] = g["similarity"].astype(float).map(similarity_band)
    g["v1"] = v1_verdicts(g, finder)
    majority = g["label"].mode().iloc[0]
    table = pd.DataFrame(
        {
            f"always '{majority}' (baseline)": metrics(
                g["label"], pd.Series(majority, index=g.index)
            ),
            "v0 (similarity bands)": metrics(g["label"], g["v0"]),
            "v1 (report card)": metrics(g["label"], g["v1"]),
        }
    )
    return table, g


def main() -> None:
    ap = argparse.ArgumentParser(description="Dupe finder eval set")
    ap.add_argument("command", choices=["score", "compare", "sample"])
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--force", action="store_true", help="overwrite a file that has labels")
    ap.add_argument("--batch", action="store_true", help="compare: score the blind batch instead")
    args = ap.parse_args()

    if args.command == "score":
        result = score(read_gold())
        print(result.to_string())
        unreviewed = int(result["labelled"].sum() - result["reviewed"].sum())
        if unreviewed:
            print(f"\n⚠️  {unreviewed} labels are unreviewed suggestions: treat as a preview.")
        return

    from dewpe.dupes.search import DupeFinder

    finder = DupeFinder(load_processed("products"))
    if args.command == "compare":
        table, g = compare(read_gold(BATCH_PATH if args.batch else GOLD_PATH), finder)
        print(table.to_string())
        print("\nv1 confusion (rows = human):")
        print(pd.crosstab(g["label"], g["v1"]).to_string())
        if args.batch:
            print("\n(blind batch: labelled without seeing v1's verdicts)")
        else:
            print("\n(in-sample: v1 was tuned on these pairs; label a fresh batch for a real test)")
        return

    if BATCH_PATH.exists() and not args.force:
        if read_gold(BATCH_PATH)["label"].astype(str).str.strip().ne("").any():
            raise SystemExit(f"{BATCH_PATH} already has labels; use --force to overwrite.")
    gold = read_gold()
    exclude = set(zip(gold.original_id, gold.dupe_id, strict=True))
    dupes = finder.find_all()
    dupes.to_parquet(PROCESSED_DIR / "dupes_v1.parquet", index=False)
    pairs = sample_pairs(dupes, load_processed("products"), n=args.n, exclude=exclude)
    pairs.to_csv(BATCH_PATH, index=False, encoding="utf-8-sig")
    print(f"wrote {len(pairs)} unlabelled pairs to {BATCH_PATH}")


if __name__ == "__main__":
    main()
