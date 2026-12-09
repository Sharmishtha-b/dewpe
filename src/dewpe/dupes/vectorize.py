"""Ingredient lists -> position-weighted TF-IDF vectors.

Each ingredient's weight = position weight x IDF:

- Position weight ``1 / log2(pos + 2)``: 1.0 for the first ingredient, 0.5 at position 2,
  ~0.23 at position 20. Labels list ingredients by concentration, so the top of the list
  defines the formula; the long tail of extracts barely moves the needle.
- IDF (smoothed, like scikit-learn): ubiquitous filler (water, glycerin, phenoxyethanol)
  counts for little; distinctive ingredients count for a lot.

Rows are L2-normalized, so a dot product is cosine similarity.

Alphabetically listed inactive ingredients (US sunscreens / acne products) share one flat
position, because their order carries no concentration information (see ``order.py``).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy import sparse
from sklearn.preprocessing import normalize

from dewpe.dupes.order import effective_positions


def position_weight(pos: np.ndarray | int) -> np.ndarray | float:
    return 1.0 / np.log2(np.asarray(pos) + 2)


def build_matrix(
    ingredient_lists: Sequence[Sequence[str]],
) -> tuple[sparse.csr_matrix, dict[str, int], np.ndarray]:
    """Return (X, vocab, idf) where X is (n_products, n_ingredients), rows L2-normalized."""
    vocab: dict[str, int] = {}
    rows, cols, pos_w = [], [], []
    for r, ings in enumerate(ingredient_lists):
        for p, ing in zip(effective_positions(ings), ings, strict=True):
            rows.append(r)
            cols.append(vocab.setdefault(ing, len(vocab)))
            pos_w.append(position_weight(p))
    n = len(ingredient_lists)
    tf = sparse.csr_matrix((pos_w, (rows, cols)), shape=(n, len(vocab)), dtype=np.float64)
    doc_freq = np.bincount(cols, minlength=len(vocab))
    idf = np.log((1 + n) / (1 + doc_freq)) + 1.0
    X = normalize(tf.multiply(idf).tocsr(), norm="l2", axis=1)
    return X, vocab, idf
