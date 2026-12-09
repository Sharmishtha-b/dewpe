"""Aspect sentiment for reviews: which aspects a review talks about, and whether it liked them.

    python -m dewpe.reviews.aspects      # all reviews -> data/processed/aspect_mentions.parquet

Rule-based on purpose: it's fast (1M reviews in minutes on a laptop), every call can be
explained ("negative because of 'broke me out'"), and the hand-labelled sentences in
``evals/aspects_gold.csv`` say how far to trust it. Rules live in ``aspects.yaml``.
"""

from __future__ import annotations

import os
import re
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd
import yaml

from dewpe.io import PROCESSED_DIR

RULES_PATH = Path(__file__).with_name("aspects.yaml")
POS, NEG, NEUTRAL = "pos", "neg", "neutral"
NEGATION_WINDOW = 5

_SENTENCE = re.compile(r"[^.!?\n]+[.!?]*")
_CLAUSE = re.compile(
    r",?\s+but\s+|;|\s+however,?\s+|,?\s+although\s+|,?\s+though\s+|,?\s+except\s+"
)
_TOKEN = re.compile(r"[a-z']+|,")
_NEGATORS = {
    "no",
    "not",
    "never",
    "without",
    "zero",
    "nor",
    "none",
    "hardly",
    "barely",
    "neither",
    "nothing",
    "dont",
    "didnt",
    "doesnt",
    "isnt",
    "wasnt",
    "wont",
    "cant",
    "havent",
    "hasnt",
    "arent",
    "werent",
    "couldnt",
    "wouldnt",
    "shouldnt",
    "aint",
    "nope",
    "non",
}
_RESOLVED_NO = re.compile(
    r"^\s*(?:it|this|this one|this product|that|that's|thankfully|luckily|fortunately)?,?\s*"
    r"(?:it\s+)?(?:didn'?t|did not|doesn'?t|does not|hasn'?t|has not|never|won'?t|wasn'?t|isn'?t|not)\b"  # noqa: E501
)
_NOT_THIS = re.compile(r"^\s*not\s+(?:with\s+)?(?:this|this one|this product|here|for me)\b")
_RESOLVED_INLINE = re.compile(
    r",\s*(?:but\s+)?(?:this one|this|it|this product|that)\s+"
    r"(?:didn'?t|did not|doesn'?t|does not|hasn'?t|has not|never|won'?t|wasn'?t|isn'?t)\b"
)
_SKIN_WORDS = r"(?:dry|oily|combination|combo|sensitive|normal|acne[- ]prone|mature|dehydrated|reactive|blemish[- ]prone)"  # noqa: E501
_SELF_DESCRIPTION = re.compile(
    rf"\b(?:(?:very|super|extremely|really|so|quite|slightly|mostly|naturally|a bit)\s+)?{_SKIN_WORDS}"  # noqa: E501
    rf"(?:\s*(?:,|/|and|&|to|-|\+)\s*(?:(?:very|super|extremely|really|slightly)\s+)?{_SKIN_WORDS})*"
    r"\s+skin(?:ned)?\b"
)


@dataclass(frozen=True)
class Aspect:
    name: str
    label: str
    mention: re.Pattern
    positive: re.Pattern
    negative: re.Pattern


@dataclass(frozen=True)
class Hit:
    aspect: str
    polarity: str  # pos / neg / neutral
    cue: str  # the words that decided it ("" if none)
    cue_type: str  # aspect / generic / resolved / hypothetical / mixed / none
    sentence: str


def _union(patterns: list[str]) -> re.Pattern:
    """One regex for a list of fragments; each must start at a word start ("thin" != "within")."""
    if not patterns:
        return re.compile(r"(?!x)x")
    return re.compile("|".join(f"(?<![a-z0-9])(?:{p})" for p in patterns))


@lru_cache(maxsize=1)
def load_rules(path: Path = RULES_PATH):
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    aspects = [
        Aspect(
            name=name,
            label=a["label"],
            mention=_union(a.get("mention", []) + a.get("positive", []) + a.get("negative", [])),
            positive=_union(a.get("positive", [])),
            negative=_union(a.get("negative", [])),
        )
        for name, a in spec["aspects"].items()
    ]
    generic = (_union(spec["generic"]["positive"]), _union(spec["generic"]["negative"]))
    any_mention = re.compile("|".join(a.mention.pattern for a in aspects))
    framing = (_union(spec["hypothetical"]), _union(spec["habitual"]))
    return aspects, generic, framing, any_mention


def aspect_labels() -> dict[str, str]:
    return {a.name: a.label for a in load_rules()[0]}


def _negated(clause: str, start: int) -> bool:
    tokens = _TOKEN.findall(clause[:start])
    if "," in tokens:
        tokens = tokens[len(tokens) - tokens[::-1].index(",") :]
    return any(
        t.replace("'", "") in _NEGATORS or t.endswith("n't") for t in tokens[-NEGATION_WINDOW:]
    )


def _cues(clause: str, positive: re.Pattern, negative: re.Pattern) -> list[tuple[int, str, str]]:
    """Non-overlapping cue matches (earliest first, longest wins), as (start, polarity, text)."""
    found = [(m.start(), m.end(), POS, m.group()) for m in positive.finditer(clause)]
    found += [(m.start(), m.end(), NEG, m.group()) for m in negative.finditer(clause)]
    found.sort(key=lambda f: (f[0], -(f[1] - f[0])))
    kept, last_end = [], -1
    for start, end, pol, text in found:
        if start >= last_end and end > start:
            kept.append((start, pol, text))
            last_end = end
    return kept


def _flip(pol: str) -> str:
    return NEG if pol == POS else POS


def _polarity(
    clause: str,
    next_clause: str,
    positive: re.Pattern,
    negative: re.Pattern,
    framing: tuple[re.Pattern, re.Pattern],
) -> tuple[str, str, str] | None:
    """(polarity, cue, cue_type) from one set of cues, or None if there are no cues."""
    cues = _cues(clause, positive, negative)
    if not cues:
        return None
    hypothetical, habitual = framing
    votes = []
    for start, pol, text in cues:
        hyp = hypothetical.search(clause, 0, start)
        if pol == NEG and not hyp:
            hyp = habitual.search(clause, 0, start)
        if _negated(clause, start):
            pol, text = _flip(pol), f"not {text}"
        if _NOT_THIS.match(next_clause):  # "...makes oily skin greasy, but not this one"
            votes.append((_flip(pol), f"{text} ... not this one", "resolved"))
            continue
        if hyp:
            if _RESOLVED_NO.match(next_clause) or _RESOLVED_INLINE.search(clause, start):
                votes.append(
                    (
                        _flip(pol),
                        f"{hyp.group()} ... {text} ... {next_clause.strip()[:25]}",
                        "resolved",
                    )
                )
            else:
                votes.append((NEUTRAL, f"{hyp.group()} ... {text}", "hypothetical"))
            continue
        votes.append((pol, text, ""))
    polar = {v[0] for v in votes if v[0] != NEUTRAL}
    if len(polar) > 1:
        return NEUTRAL, " / ".join(v[1] for v in votes), "mixed"
    if polar:
        pol = polar.pop()
        chosen = [v for v in votes if v[0] == pol]
        return pol, " / ".join(v[1] for v in chosen), chosen[0][2]
    return NEUTRAL, votes[0][1], votes[0][2]


def analyze(text: str) -> list[Hit]:
    """Aspect hits in one review, one per (sentence, aspect) that mentions it."""
    aspects, (g_pos, g_neg), framing, any_mention = load_rules()
    if not isinstance(text, str) or not text:
        return []
    hits: list[Hit] = []
    for sm in _SENTENCE.finditer(text):
        sentence = sm.group().strip()
        low = _SELF_DESCRIPTION.sub(" my skin type ", sentence.lower())
        if not any_mention.search(low):
            continue
        clauses = _CLAUSE.split(low)
        for a in aspects:
            best: tuple[str, str, str] | None = None  # last polar clause wins
            mentioned = False
            for k, clause in enumerate(clauses):
                if not a.mention.search(clause):
                    continue
                mentioned = True
                nxt = clauses[k + 1] if k + 1 < len(clauses) else ""
                res = _polarity(clause, nxt, a.positive, a.negative, framing)
                if res is not None:
                    res = (*res[:2], res[2] or "aspect")
                else:
                    res = _polarity(clause, nxt, g_pos, g_neg, framing)
                    res = (*res[:2], "generic" if not res[2] else res[2]) if res else None
                if res and (best is None or res[0] != NEUTRAL):
                    best = res
            if mentioned:
                pol, cue, kind = best or (NEUTRAL, "", "none")
                hits.append(Hit(a.name, pol, cue, kind, sentence))
    return hits


COLUMNS = ["review_id", "aspect", "polarity", "cue", "cue_type", "sentence"]


def _rows(ids: list[int], texts: list[str]) -> list[tuple]:
    return [
        (rid, h.aspect, h.polarity, h.cue, h.cue_type, h.sentence)
        for rid, text in zip(ids, texts, strict=True)
        for h in analyze(text)
    ]


def extract(reviews: pd.DataFrame, workers: int = 1, chunk: int = 25_000) -> pd.DataFrame:
    """One row per (review, sentence, aspect) mention. ``workers > 1`` uses several cores."""
    ids, texts = reviews["review_id"].tolist(), reviews["review_text"].tolist()
    if workers <= 1:
        rows = _rows(ids, texts)
    else:
        spans = range(0, len(ids), chunk)
        with ProcessPoolExecutor(workers) as pool:
            parts = pool.map(
                _rows, [ids[i : i + chunk] for i in spans], [texts[i : i + chunk] for i in spans]
            )
            rows = [r for part in parts for r in part]
    out = pd.DataFrame(rows, columns=COLUMNS)
    for c in ("aspect", "polarity", "cue_type"):
        out[c] = out[c].astype("category")
    return out


def main() -> None:
    t = time.perf_counter()
    reviews = pd.read_parquet(
        PROCESSED_DIR / "reviews.parquet", columns=["review_id", "review_text"]
    )
    mentions = extract(reviews, workers=max(1, (os.cpu_count() or 2) - 1))
    mentions.to_parquet(PROCESSED_DIR / "aspect_mentions.parquet", index=False)
    print(
        f"{len(mentions):,} aspect mentions from {mentions.review_id.nunique():,} reviews "
        f"({time.perf_counter() - t:.0f}s)"
    )
    print(pd.crosstab(mentions.aspect, mentions.polarity).to_string())


if __name__ == "__main__":
    main()
