import json
import math

import numpy as np
import pandas as pd
import pytest

from dewpe.io import PROCESSED_DIR
from dewpe.web.export import clean, quotes_by_product, safety, site_products


def test_clean_makes_json_safe():
    out = clean({"a": math.nan, "b": np.array([1, 2]), "c": [np.float64(1.5), None]})
    assert out == {"a": None, "b": [1, 2], "c": [1.5, None]}
    json.dumps(out, allow_nan=False)  # would raise on NaN


def test_site_products_drop_gift_sets_but_keep_minis():
    p = pd.DataFrame(
        {
            "product_id": ["a", "b", "c"],
            "brand_name": ["Z", "A", "M"],
            "product_name": ["Cream", "Serum", "Kit"],
            "exclusion_reason": [None, "mini size", "category: Value & Gift Sets"],
        }
    )
    assert site_products(p)["product_id"].tolist() == ["b", "a"]


def test_safety_splits_cautions_from_info():
    assert safety(["fragrance", "sunscreen"]) == {
        "cautions": ["Added fragrance"],
        "info": ["Sunscreen filters - SPF not verified"],
    }


def test_quotes_need_star_rating_to_agree_and_positives_come_first():
    q = pd.DataFrame(
        {
            "product_id": ["p"] * 4,
            "skin_type": ["all"] * 4,
            "aspect": ["texture"] * 4,
            "polarity": ["neg", "neg", "pos", "pos"],
            "sentence": ["bad, 2 stars", "misread, 5 stars", "good, 5 stars", "misread, 1 star"],
            "rating": [2, 5, 5, 1],
            "helpful votes": [9, 50, 3, 40],
        }
    )
    got = quotes_by_product(q)["p"]["all"]["texture"]
    assert [x["s"] for x in got] == ["good, 5 stars", "bad, 2 stars"]
    assert got[0] == {"p": "pos", "s": "good, 5 stars", "r": 5, "h": 3}


@pytest.mark.skipif(
    not (PROCESSED_DIR / "catalog.parquet").exists(), reason="processed data not built"
)
def test_export_writes_index_and_product_files(tmp_path):
    from dewpe.io import load_processed
    from dewpe.web.export import export

    cat = load_processed("catalog")
    skinsort_id = cat.loc[(cat.source == "skinsort") & cat.in_dupe_pool, "product_id"].iloc[0]
    export(tmp_path, only={"P7880", skinsort_id})  # fresh Soy cleanser has dupes
    idx = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert len(idx["aspects"]) == 7 and len(idx["products"]) == 2
    assert {"index.json", "rules.json", "vectors.json"} <= {f.name for f in tmp_path.iterdir()}

    doc = json.loads((tmp_path / "p" / "P7880.json").read_text(encoding="utf-8"))
    assert set(doc["tea"]) == {"all", "dry", "oily", "combination", "normal"}
    assert all(len(rows) == 7 for rows in doc["tea"].values())
    assert doc["dupes"] and {d["match"] for d in doc["dupes"]} <= {"dupe", "close", "similar"}

    other = json.loads((tmp_path / "p" / f"{skinsort_id}.json").read_text(encoding="utf-8"))
    assert other["tea"] is None and other["price"] is None and other["ingredients"]
