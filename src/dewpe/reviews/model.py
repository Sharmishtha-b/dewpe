"""Aspect polarity with a pretrained sentiment model (the rules still decide *which* aspect).

    python -m dewpe.reviews.model --model absa      # relabel every mention (GPU: ~10 min)

The blind check showed the rules find the right aspect (93%) but miss many opinions
("glowy without being oily", "a fragrance I don't like"). So the rules keep the aspect
detection and a model judges the polarity:

- ``absa``: yangheng/deberta-v3-base-absa-v1.1, made for aspect sentiment. It reads the whole
  sentence plus the aspect ("scent") and says how the sentence feels about *that* aspect.
- ``roberta``: cardiffnlp/twitter-roberta-base-sentiment-latest, a general sentiment model,
  given only the clause that mentions the aspect.

Needs the optional ``models`` extra (torch + transformers). See README > Setup.
"""

from __future__ import annotations

import argparse
import re
import time
from dataclasses import dataclass

import pandas as pd

from dewpe.io import PROCESSED_DIR, load_processed
from dewpe.reviews.aspects import _CLAUSE, load_rules


@dataclass(frozen=True)
class ModelSpec:
    name: str
    hub_id: str
    pair: bool  # True: (sentence, aspect term) pair; False: the aspect's clause alone


MODELS = {
    "absa": ModelSpec("absa", "yangheng/deberta-v3-base-absa-v1.1", pair=True),
    "roberta": ModelSpec("roberta", "cardiffnlp/twitter-roberta-base-sentiment-latest", pair=False),
}
# How each aspect is named to the model: always as a quality the product should HAVE. An
# aspect model judges feelings about the named thing, so "breakouts" or "price" flips the
# meaning ("reduced my redness" is negative about redness but good for the product).
ASPECT_TERMS = {
    "hydration": "hydration",
    "texture": "texture",
    "breakouts": "clear skin",
    "irritation": "gentleness",
    "scent": "scent",
    "oil_control": "oil control",
    "value": "value for money",
}
_LABELS = {"positive": "pos", "negative": "neg", "neutral": "neutral"}
_CLAUSE_I = re.compile(_CLAUSE.pattern, re.IGNORECASE)


def aspect_clause(sentence: str, aspect: str) -> str:
    """The part of the sentence that talks about the aspect (whole sentence if unclear)."""
    mention = {a.name: a.mention for a in load_rules()[0]}[aspect]
    for clause in _CLAUSE_I.split(sentence):
        if mention.search(clause.lower()):
            return clause.strip()
    return sentence


class PolarityModel:
    def __init__(self, spec: ModelSpec, device: str | None = None, batch_size: int = 128):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.spec, self.batch_size, self.torch = spec, batch_size, torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(spec.hub_id)
        self.model = AutoModelForSequenceClassification.from_pretrained(spec.hub_id)
        self.model.to(self.device).eval()
        if self.device == "cuda":
            self.model.half()
        id2label = self.model.config.id2label
        self.labels = [_LABELS[id2label[i].lower()] for i in range(len(id2label))]

    def _inputs(self, sentences: list[str], aspects: list[str]):
        if self.spec.pair:
            return sentences, [ASPECT_TERMS[a] for a in aspects]
        return [aspect_clause(s, a) for s, a in zip(sentences, aspects, strict=True)], None

    def predict(self, sentences: list[str], aspects: list[str]) -> pd.DataFrame:
        """polarity + confidence per (sentence, aspect); longest-first batches to cut padding."""
        first, second = self._inputs(sentences, aspects)
        order = sorted(range(len(first)), key=lambda i: -len(first[i]))
        pol, conf = [""] * len(first), [0.0] * len(first)
        torch = self.torch
        with torch.inference_mode():
            for b in range(0, len(order), self.batch_size):
                idx = order[b : b + self.batch_size]
                enc = self.tok(
                    [first[i] for i in idx],
                    [second[i] for i in idx] if second else None,
                    padding=True,
                    truncation=True,
                    max_length=128,
                    return_tensors="pt",
                ).to(self.device)
                probs = torch.softmax(self.model(**enc).logits.float(), dim=-1)
                p, k = probs.max(dim=-1)
                for i, pi, ki in zip(idx, p.tolist(), k.tolist(), strict=True):
                    pol[i], conf[i] = self.labels[ki], pi
        return pd.DataFrame({"polarity": pol, "confidence": conf})


def relabel(mentions: pd.DataFrame, model: PolarityModel, chunk: int = 200_000) -> pd.DataFrame:
    """Model polarity for every mention; the rules' answer is kept as ``polarity_rules``."""
    out = mentions.rename(columns={"polarity": "polarity_rules"}).copy()
    keys = out[["sentence", "aspect"]].astype(str)
    uniq = keys.drop_duplicates().reset_index(drop=True)
    parts = []
    t = time.perf_counter()
    for s in range(0, len(uniq), chunk):
        u = uniq.iloc[s : s + chunk]
        parts.append(model.predict(u.sentence.tolist(), u.aspect.tolist()).set_index(u.index))
        done = min(s + chunk, len(uniq))
        print(f"  {done:,}/{len(uniq):,} unique ({time.perf_counter() - t:.0f}s)", flush=True)
    uniq = uniq.join(pd.concat(parts))
    out = out.merge(uniq, on=["sentence", "aspect"], how="left", suffixes=("", "_m"))
    out["polarity"] = out["polarity"].astype("category")
    out["aspect"] = out["aspect"].astype("category")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Relabel aspect polarity with a sentiment model")
    ap.add_argument("--model", choices=sorted(MODELS), default="absa")
    ap.add_argument("--batch-size", type=int, default=128)
    args = ap.parse_args()
    mentions = load_processed("aspect_mentions")
    if "polarity_rules" in mentions:  # already relabelled once: start from the rules again
        mentions = mentions.drop(columns=["polarity", "confidence"], errors="ignore").rename(
            columns={"polarity_rules": "polarity"}
        )
    model = PolarityModel(MODELS[args.model], batch_size=args.batch_size)
    print(f"{args.model} on {model.device}: {len(mentions):,} mentions")
    out = relabel(mentions, model)
    out.to_parquet(PROCESSED_DIR / "aspect_mentions.parquet", index=False)
    print(pd.crosstab(out.polarity_rules, out.polarity, margins=True).to_string())


if __name__ == "__main__":
    main()
