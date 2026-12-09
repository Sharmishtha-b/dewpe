"""Loading raw Sephora CSVs and reading/writing processed tables."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"

REVIEW_DTYPES = {
    "author_id": "string",
    "product_id": "string",
    "skin_type": "category",
    "skin_tone": "category",
    "eye_color": "category",
    "hair_color": "category",
}


def load_products(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Raw product table, one row per product (8,494 rows, all categories)."""
    return pd.read_csv(raw_dir / "product_info.csv", dtype={"product_id": "string"})


def load_reviews(raw_dir: Path = RAW_DIR, columns: list[str] | None = None) -> pd.DataFrame:
    """All review CSVs stacked into one frame (~1.09M rows).

    The raw files carry a leftover pandas index as an unnamed first column; it is dropped.
    Pass ``columns`` to load only what you need (review_text is most of the memory).
    """
    files = sorted(raw_dir.glob("reviews_*.csv"))
    if not files:
        raise FileNotFoundError(f"No reviews_*.csv files in {raw_dir}. See README > Data.")
    frames = []
    for f in files:
        df = pd.read_csv(f, index_col=0, low_memory=False, dtype=REVIEW_DTYPES)
        frames.append(df if columns is None else df[columns])
    out = pd.concat(frames, ignore_index=True)
    if "submission_time" in out.columns:
        out["submission_time"] = pd.to_datetime(out["submission_time"], errors="coerce")
    return out


def load_processed(name: str, processed_dir: Path = PROCESSED_DIR) -> pd.DataFrame:
    """Read a table written by ``dewpe.build`` (e.g. ``"products"``)."""
    path = processed_dir / f"{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run `python -m dewpe.build` first.")
    return pd.read_parquet(path)
