"""One-click labelling pages for Dewpe's eval sets.

    python -m dewpe.label --task pairs     # dupe pairs  -> evals/dupes_gold_batch2.csv
    python -m dewpe.label --task aspects   # sentences   -> evals/aspects_gold.csv

Then open http://localhost:8765. Every click is saved straight into the CSV. The pages never
show the model's answer, so there's nothing to anchor on.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pandas as pd

PORT = 8765
PAGES = Path(__file__).with_name("label_pages")


@dataclass(frozen=True)
class Task:
    path: Path
    page: str
    labels: tuple[str, ...]
    id_col: str
    payload: Callable[[pd.DataFrame], list[dict]]


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, keep_default_na=False, encoding="utf-8-sig")


def save_label(
    path: Path, item_id: int, label: str, labels: tuple[str, ...], id_col: str = "item_id"
) -> int:
    """Write one label (marked reviewed); returns how many items are labelled now."""
    if label not in labels:
        raise ValueError(f"label must be one of {labels}")
    df = read_csv(path)
    hit = df[id_col].astype(int) == int(item_id)
    if not hit.any():
        raise KeyError(item_id)
    df.loc[hit, "label"] = label
    df.loc[hit, "reviewed"] = "y"
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return int(df["label"].isin(labels).sum())


# --- task: dupe pairs ---------------------------------------------------------------------


def _pairs_payload(batch: pd.DataFrame) -> list[dict]:
    from dewpe.io import load_processed

    p = load_processed("products").set_index("product_id")

    def side(pid: str, name: str, price: float) -> dict:
        r = p.loc[pid]
        return {
            "name": name,
            "price": float(price),
            "size": r["size"] if isinstance(r["size"], str) else "",
            "ingredients": [str(x) for x in r["ingredients"]],
            "highlights": [str(x) for x in r["highlights"]],
        }

    return [
        {
            "id": int(row.pair_id),
            "category": row.category,
            "savings_pct": float(row.savings_pct),
            "label": str(row.label).strip(),
            "original": side(row.original_id, row.original, row.original_price),
            "dupe": side(row.dupe_id, row.dupe, row.dupe_price),
        }
        for row in batch.itertuples()
    ]


# --- task: aspect sentences ---------------------------------------------------------------


def _aspects_payload(items: pd.DataFrame) -> list[dict]:
    from dewpe.reviews.aspects import aspect_labels

    names = aspect_labels()
    return [
        {
            "id": int(row.item_id),
            "aspect": names.get(row.aspect, row.aspect),
            "sentence": row.sentence,
            "product": row.product,
            "label": str(row.label).strip(),
        }
        for row in items.itertuples()
    ]


def tasks() -> dict[str, Task]:
    from dewpe.dupes.evaluate import BATCH_PATH
    from dewpe.reviews.evaluate import GOLD_PATH as ASPECTS_PATH
    from dewpe.reviews.evaluate import RANDOM_PATH

    return {
        "aspects-random": Task(
            RANDOM_PATH,
            "aspects.html",
            ("pos", "neg", "neutral", "off"),
            "item_id",
            _aspects_payload,
        ),
        "pairs": Task(
            BATCH_PATH, "pairs.html", ("dupe", "close", "nope"), "pair_id", _pairs_payload
        ),
        "aspects": Task(
            ASPECTS_PATH,
            "aspects.html",
            ("pos", "neg", "neutral", "off"),
            "item_id",
            _aspects_payload,
        ),
    }


def make_handler(task: Task):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            if self.path != "/":
                return self._send(404, b"not found", "text/plain")
            data = json.dumps(task.payload(read_csv(task.path)))
            html = (PAGES / task.page).read_text(encoding="utf-8").replace("__ITEMS__", data)
            self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")

        def do_POST(self):  # noqa: N802
            if self.path != "/label":
                return self._send(404, b"not found", "text/plain")
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            try:
                done = save_label(task.path, body["id"], body["label"], task.labels, task.id_col)
            except (KeyError, ValueError) as e:
                return self._send(400, str(e).encode(), "text/plain")
            self._send(200, json.dumps({"labelled": done}).encode(), "application/json")

        def log_message(self, *args):  # keep the console quiet
            pass

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="Label an eval set in the browser")
    ap.add_argument("--task", choices=["pairs", "aspects", "aspects-random"], default="aspects")
    ap.add_argument("--port", type=int, default=PORT)
    args = ap.parse_args()
    task = tasks()[args.task]
    server = HTTPServer(("127.0.0.1", args.port), make_handler(task))
    print(f"labelling {task.path.name} at http://localhost:{args.port}  (Ctrl+C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()
