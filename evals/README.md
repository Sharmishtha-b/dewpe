# Evals

## `dupes_gold.csv`: dupe finder, hand-labelled

These are 30 best-match pairs from dupe finder v0. Half are from the "dupe" band (similarity ≥ 0.50) and the rest from the "close" band (0.30–0.50), spread across categories.

**How to review:** every row already has a *suggested* `label` and a one-line `why`. Open the CSV (Excel works) and, for each row:
1. Read the `why` and glance at `original_top10` / `dupe_top10`.
2. If you disagree, change `label`. Add a `notes` entry whenever the call wasn't obvious.
3. Put `y` in `reviewed`.

Only reviewed rows count as a real result. The scorer reports how many are still unreviewed suggestions.

| label | Use it when… |
|---|---|
| `dupe` | You'd tell a friend "same thing, cheaper". Same job, same key actives, similar base (texture/type), and nothing new that changes how it behaves. |
| `close` | Same job and same hero ingredient(s), but a noticeably different base (cream vs gel, oil vs serum) or a meaningful extra active. A reasonable swap, not a twin. |
| `nope` | Different job, the match is only on filler, or the "dupe" changes something important (adds an exfoliant, wrong product type, single-use vs bottle…). |

Rules of thumb:
- Judge the formula, not the brand or packaging.
- Same parent company (e.g. Estée Lauder / Clinique) is fine. Note it.
- For sunscreens, judge the filters and texture only. Never assume equal SPF.

**Then score it:**

```powershell
python -m dewpe.dupes.evaluate score
```

This reports, for each predicted band, the share of pairs you agreed were dupe / dupe-or-close. If the "dupe" band scores below ~70% dupe-or-close, the 0.50 threshold is too loose. If the "close" band scores high, it may be too strict.

To regenerate the sample (for example after changing the finder), run `python -m dewpe.dupes.evaluate sample`. It refuses to overwrite a file that already has labels unless you pass `--force`.

## v1 and the blind batch

- `python -m dewpe.dupes.evaluate compare` scores v0, v1 and an "always close" baseline on `dupes_gold.csv`. v1's thresholds were tuned while reading these pairs, so treat that result as in-sample.
- `python -m dewpe.dupes.evaluate sample` writes `dupes_gold_batch2.csv`: 30 fresh v1 matches that aren't in the first set, shuffled, **with no verdicts shown**. Label them with the same rubric *before* running `compare` on them. That's the honest test.

## Aspect sentences (Phase 2)

`aspects_gold.csv`: 42 review sentences, 2 per aspect x predicted polarity, sampled after the rules were frozen. Label each with `pos` / `neg` / `neutral` (no clear opinion, or both) / `off` (not really about that aspect) using `python -m dewpe.label --task aspects`, then `python -m dewpe.reviews.evaluate score`. Scores are re-weighted by how common each cell is in the full data, and compared with using the review's star rating as the answer.
