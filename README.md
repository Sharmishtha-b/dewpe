# Dewpe ✨

> same glow, smaller price.

**Try it:** https://sharmishtha-b.github.io/dewpe/

Dewpe finds cheaper skincare with near-identical ingredients, flags anything sketchy a "dupe" sneaks in, and tells you what people with *your* skin type actually say about a product.

**Status:** Phase 3.5: a cute static website with 15.9k products (Sephora + Skinsort), dupes for 87% of non-budget products, an ingredient checker with an avoid list, a routine shelf with clash warnings, side-by-side compare and shop by need. No server needed. Phase 2: a skin-type advisor over 1.09M reviews (7 aspects). Blind check: it finds the right aspect 93% of the time, but its positive/negative calls (56%) are no better than star ratings yet. Phase 1: dupe finder v1 with a five-check "dupe report card".

## What it does

- **Dupe finder**: matches products by ingredient list, within the same category, sharing the same key actives, and at least 40% cheaper *per ml* (not per bottle, we're not falling for mini sizes).
- **Safety delta**: flags when a dupe adds something the original doesn't have (fragrance, essential oils, common allergens, etc.).
- **Skin-type advisor**: what reviewers with dry / oily / combination / normal skin say about hydration, texture, breakouts, irritation, scent, oil control and value, compared with similar products, with the review sentences as receipts.
- **Ingredient checker**: paste any label and see what each ingredient does, the key actives, heads-ups, your avoid list, and the most similar formulas in the catalogue.
- **My shelf**: save products as AM / PM; Dewpe orders the steps, flags combinations that can irritate (retinoids + acids, no morning sunscreen…) and shows the dupe swaps and what they'd save.
- **Compare** any two products side by side, and **shop by need** (type × concern × budget) with a top pick and a best-value pick.
- **Ask Dewpe** *(later)*: a chat advisor that answers from real reviews and shows its receipts.

## Data

Built on the Kaggle dataset [Sephora Products and Skincare Reviews](https://www.kaggle.com/datasets/nadyinky/sephora-products-and-skincare-reviews) (~8.5k products, ~1M skincare reviews).

> ⚠️ The data was scraped in **March 2023**, so prices and product lineups are dated.

To get it:

1. Get a Kaggle API token (Kaggle → Settings → Create New Token) and save `kaggle.json` to `~/.kaggle/` (Windows: `%USERPROFILE%\.kaggle\`). Never commit it.
2. Download into `data/raw/`:

```bash
kaggle datasets download -d nadyinky/sephora-products-and-skincare-reviews -p data/raw --unzip
```

You should end up with `product_info.csv` and five `reviews_*.csv` files.

3. For the bigger catalogue, download the [Skinsort database](https://www.kaggle.com/datasets/kazireyazulhasan/19000-skincare-products-database-of-skinsort) (~19k products, ingredient lists only, no prices or reviews) and save its CSV as `data/raw/skinsort_products.csv`:

```bash
kaggle datasets download -d kazireyazulhasan/19000-skincare-products-database-of-skinsort -p data/raw/skinsort --unzip
```

Skinsort products that Sephora also sells are dropped. Their prices are **brand price tiers** ($ to $$$$): the brand's median price at Sephora if it sells there, otherwise a hand-written estimate in `catalog/brand_tiers.yaml`.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -e ".[dev]"
```

## Run it

```bash
python -m dewpe.build                    # raw CSVs -> data/processed/*.parquet (~2 min)
python -m dewpe.reviews.aspects          # aspect sentiment for every review (~80s, all cores)
python -m dewpe.reviews.summary          # per product x skin type x aspect + quotes (~5s)
python -m dewpe.catalog.build           # Sephora + Skinsort -> data/processed/catalog.parquet
python -m dewpe.web.export              # website data -> site/data/ (~3 min)
python -m http.server 8600 --directory site   # the website, at http://localhost:8600
python scripts/deploy.py                 # put the website online (gh-pages branch)
jupyter lab                              # notebooks 01_explore ... 04_skin_type_advisor
python -m dewpe.dupes.evaluate compare   # dupe finder: v0 vs v1 vs a baseline
python -m dewpe.label --task aspects     # label eval sentences in the browser
python -m dewpe.reviews.evaluate score   # aspect rules vs your labels
pytest                                   # 133 tests
```

Or from Python:

```python
from dewpe.io import load_processed
from dewpe.dupes.search import DupeFinder

finder = DupeFinder(load_processed("products"))
finder.find("<product_id>")                 # ranked dupes + report card columns
finder.report_card("<original_id>", "<dupe_id>").summary()

from dewpe.reviews.summary import Advisor

advisor = Advisor()
advisor.report("<product_id>", "oily")       # verdict per aspect vs similar products
advisor.quotes("<product_id>", "oily", "texture")   # the sentences behind it
```

## How the dupe finder works (v1)

**Step 1: candidates.** Same **category**, different **brand**, **≥40% cheaper per ml** (and not pricier at the till), carries **all the original's hero actives**, **doesn't add a caution flag** (fragrance, essential oils, camphor/menthol, …), and ingredient similarity **≥ 0.30**. Similarity is cosine over **position-weighted TF-IDF** vectors of normalized INCI names (`Water/Aqua/Eau` → `water`, `Oat Kernel Flour` → `avena sativa kernel flour`).

**Step 2: the dupe report card.** Ingredient-list similarity alone fooled v0 (only 3 of its 15 "dupes" held up), so every candidate is graded on five checks:

| check | question |
|---|---|
| overlap | how much of each formula is shared (by position and rarity)? |
| order | are shared ingredients at similar concentrations? (*unknown* for alphabetical drug-facts labels) |
| actives | same key actives, similar positions, same UV filters, same stated %? |
| formulation | same format (gel, cream, oil, balm…) and base? |
| intended use | same concerns (Sephora "Good for" tags + name claims)? |

✅ **dupe** = all pass · 🟡 **close** = some partial, reasons shown · ❌ **nope** = overlap or actives fails (not shown).

**How well it works** (30 hand-labelled pairs; in-sample, since v1 was tuned on them):

| | accuracy | "dupe" calls that were right |
|---|---|---|
| always say "close" | 77% | n/a |
| v0 (similarity) | 50% | 3 / 15 |
| v1 (report card) | 90% | 3 / 3 |

**Blind check** (10 new pairs, labelled without seeing v1's verdicts): v1 called all 10 "close" and got 6 right, which is no better than always saying "close". The 3 nopes and 1 dupe share 15–35% of the original's formula, the same range as real close matches, so the ingredient list alone can't separate them. Texture and feel from reviews (Phase 2) is the next signal to add.

Across the catalogue, 132 of 1,758 products get a safe close-or-better match (median 64% cheaper per ml), but only **3 pass all five checks**. Overlap is the usual blocker: cheaper products usually share the base, not the whole formula. v1 still can't tell apart two "nope" cases (products that share only sunscreen filters, and eye creams doing different jobs). See `notebooks/03_dupes_v1`.

## How the skin-type advisor works (Phase 2)

1. **Find aspects.** Each review is split into sentences and clauses ("but", "however"). Phrase rules in `reviews/aspects.yaml` spot 7 aspects (hydration, texture & feel, breakouts, irritation, scent, oil control, value) and their polarity: *"broke me out"* is negative, *"didn't break me out"* positive, *"I was worried it would break me out, but it didn't"* positive. *"I have oily skin"* describes the reviewer, not the product, so it's ignored.
2. **One vote per review** per aspect (positive / negative / mixed / neutral).
3. **Compare with similar products** (same category, same skin type). Base rates differ a lot: people mostly mention breakouts when they happen. 👍/👎 need 15+ opinions, an 8-point gap and 99% confidence; anything else is "typical" or "too few reviews".
4. **Gifted reviews are left out**: the 14% that say they got the product free recommend it 92% of the time, against 82% for everyone else.

Rules over a model: 1.09M reviews in ~80s on a laptop, and every call is explainable. 85% of reviews mention at least one aspect.

What it found (`notebooks/04_skin_type_advisor`):
- Skin type changes *what* people talk about more than *how happy* they are. Oily skin mentions oil control 2.6× as often as dry skin and breakouts 1.8× as often, but % positive per aspect is within ~3 points across skin types.
- 105 clear skin-type splits across 89 popular products, e.g. dry skin likes the texture of The Ordinary's Hyaluronic Acid 2% + B5 less than other skin types do (27% vs 37% positive).
- Reviews catch what ingredient lists can't: the 100%-argan-oil dupe scores far worse than the original on scent (41% vs 78% positive) and feel (57% vs 80%).

**How far to trust it** (42 sentences, sampled after the rules were frozen and labelled blind; weighted to the real mix):

| | agrees with a human |
|---|---|
| always say "positive" | 50% |
| use the review's star rating | 58% |
| aspect rules | 56% |
| sentiment model (DeBERTa aspect model, `reviews/model.py`) | 57% |

- Finding the aspect works: 93% of flagged sentences really were about it.
- Polarity is the weak part. When the rules commit to positive or negative they're right 69% of the time and flat-out reversed 12% of the time. Most misses are opinions the rules don't see: *"without being oily"*, *"a fragrance I don't like"*, *"pricey, but the quality matches"*.
- With 38 on-topic sentences the margin is about ±16 points, so rules, stars and "always positive" can't be told apart yet. Treat the advisor's percentages as directional.
- A pretrained aspect-sentiment model didn't clearly beat the rules either: better at spotting positives (15 of 18 vs 11), but it almost never says "no opinion" (1 of 9). The first try scored 52% until the aspects were named as qualities ("clear skin", not "breakouts"), so 57% is a second attempt on the same sentences. The advisor still uses the rules; the model is optional (`pip install -e ".[models]"`).

## The website

`site/` is a plain static site (HTML + CSS + JavaScript modules, no build step). Everything is precomputed by
`python -m dewpe.web.export` into `site/data/`: `index.json` (compact product list for search and shop), one file per product in `p/`, `rules.json` (the ingredient rules, so the checker in the browser labels things exactly like Python does) and `vectors.json` (ingredient weights for similarity). It can be hosted anywhere that serves files.

Pages: `#/` search, `#/p/<id>` product (dupes / ingredients / reviews / similar), `#/shop?kind=&need=&max=`, `#/check`, `#/shelf`, `#/compare/<a>/<b>`, `#/about`. Old `#p=` links still work. Skin type, avoid list, shelf and compare tray live in the browser's localStorage, nothing is sent anywhere.

- **Dupes always show the closest cheaper options**, grouped as near twins (✅ report card passes), close matches, and similar vibe (cheaper, similar formula, but missing a key active; the reason is shown). Cheaper means ≥10% cheaper per ml when both prices are known, otherwise a lower price tier. Products in the $ tier, or with no known tier, get "similar formulas" instead.
- Product pictures are illustrations (shape by type, colour by brand): there's no free photo source that covers the catalogue.
- Review quotes ("receipts") only show when the star rating agrees with the sentence, so obvious misreads don't become receipts.
- Re-run the export after rebuilding data or changing the dupe finder or aspect rules.

## Project layout

```
data/{raw,interim,processed}/   # gitignored
notebooks/                      # .py (source, diff-friendly) + .ipynb (with outputs)
src/dewpe/
  io.py, build.py               # loading + building processed tables
  clean/                        # ingredient + price/size parsing
  clean/profile.py              # format, base, concerns, skin types, stated %
  clean/reviews.py              # review text cleanup, gifted-review detection
  dupes/                        # actives, order, vectorizing, scorecard, search, evaluation
  reviews/                      # aspect rules (aspects.yaml), summary + Advisor, evaluation
  catalog/                      # Sephora + Skinsort catalogue: brands, price tiers, product kinds
  web/export.py                 # precomputes site/data/*.json for the website
  web/guide.py                  # ingredient roles (ingredient_guide.yaml), needs, avoid list
  label.py, label_pages/        # one-click labelling pages for the eval sets
  safety/                       # flag rules (safety_lists.yaml) + safety delta
  viz.py                        # shared chart styling
evals/                          # hand-labelled gold sets + rubric
site/                           # the website: index.html, style.css, js/*.js, data/
tests/
```

## Roadmap

- [x] **Phase 1**: clean data, explore, dupe finder v0 → v1 report card, 30-pair labelled eval
- [x] Blind eval batch: 10 pairs; v1 matched the always-"close" baseline (60%)
- [x] **Phase 2**: aspect sentiment by skin type (rules, 7 aspects, advisor)
- [x] Phase 2 eval: 42 blind sentences; aspect detection 93%, polarity 56% (≈ star rating)
- [x] **Phase 3**: website: search a product + pick your skin type → dupes with report cards, review comparison, skin-type verdicts and quotes
- [x] Phase 3.5: 19k Skinsort products + price tiers (dupe coverage 10% → 87%), ingredient checker, shelf, compare, shop by need
- [ ] **Phase 4**: RAG advisor with citations + evals

## Disclaimer

Dewpe is a data project, not a dermatologist. Ingredient lists don't show concentrations, and "similar ingredients" ≠ "same product" (especially for sunscreens, SPF can't be inferred from ingredients). Patch test, and ask a professional about anything medical.
