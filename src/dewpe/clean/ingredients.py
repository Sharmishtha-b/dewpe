"""Turn Sephora's ingredient strings into clean, comparable ingredient lists.

Raw values are stringified Python lists. Three shapes show up:

1. One string holding the whole comma-separated list (most products).
2. One list chopped into fragments, sometimes mid-word (``"Vitis Vinif"``, ``"era (Grape)..."``).
3. Kits: header items ending in ``":"`` (``"Step 1:"``, ``"The Essence:"``), each followed by
   that component's list.

Every token is reduced to a canonical key so that ``Water/Aqua/Eau``, ``Aqua (Water)`` and
``water`` all become ``water``, and ``Coco-Glucoside`` matches ``coco-glucoside``.
Order is kept: labels list ingredients from highest to lowest concentration (above 1%).
"""

from __future__ import annotations

import ast
import re
import warnings
from dataclasses import dataclass, field

_HEADER = re.compile(r"^[^,]{2,120}:\s*$")
_PREFIX_LABEL = re.compile(r"^[^:,()]{0,40}:\s*(?=\S)")  # "Inactive Ingredients: water"
_FOOTNOTE_START = ("*", "†", "‡", "^")
_QUALIFIERS = re.compile(
    r"\b(?:certified organic|organic|wildcrafted|unrefined|virgin|cold pressed|coldpressed)\b"
)
_FRENCH_ALIAS = re.compile(r"/(?:extrait|cire|huile|beurre|parfum de)\b.*$")
_MARKETING = re.compile(
    r"\b(?:ingredients?|helps?|provides?|supports?|improves?|boosting|properties|"
    r"skin[’']s|appearance|blend|complex of)\b"
)
_PERCENT = re.compile(r"\d+(?:\.\d+)?\s*%")
_LETTER_HYPHEN = re.compile(r"(?<=[a-z])-(?=[a-z])")
_SYMBOLS = re.compile(r"[*†‡^®™•]")
_SPACES = re.compile(r"\s+")

_WATER = re.compile(
    r"^(?:purified |deionized |distilled )?(?:water|aqua|eau)(?:/(?:water|aqua|eau))*$"
)
_FRAGRANCE = re.compile(r"^(?:fragrance|parfum|perfume)(?:/(?:fragrance|parfum|perfume))*$")

SYNONYMS = {
    "alcohol denat": "alcohol denat",
    "denatured alcohol": "alcohol denat",
    "sd alcohol 40-b": "alcohol denat",
    "sd alcohol 40b": "alcohol denat",
    "vitamin e": "tocopherol",
    "vitamin c": "ascorbic acid",
    "glycerine": "glycerin",
    # Common (non-INCI) names some brands use -> INCI, so the same ingredient matches.
    "shea butter": "butyrospermum parkii butter",
    "oat kernel flour": "avena sativa kernel flour",
    "witch hazel water": "hamamelis virginiana water",
    "witch hazel leaf water": "hamamelis virginiana leaf water",
    "sweet almond oil": "prunus amygdalus dulcis oil",
    "apricot kernel oil": "prunus armeniaca kernel oil",
    "avocado oil": "persea gratissima oil",
    "jojoba oil": "simmondsia chinensis seed oil",
    "jojoba seed oil": "simmondsia chinensis seed oil",
    "sunflower seed oil": "helianthus annuus seed oil",
    "coconut oil": "cocos nucifera oil",
    "olive oil": "olea europaea fruit oil",
    "grape seed oil": "vitis vinifera seed oil",
    "rosehip oil": "rosa canina fruit oil",
    "argan oil": "argania spinosa kernel oil",
    "green tea extract": "camellia sinensis leaf extract",
    "candelilla cera": "euphorbia cerifera wax",
    "euphorbia cerifera cera": "euphorbia cerifera wax",
    "honey/mel/miel": "honey",
    "mel": "honey",
}

# Word-level typos seen in the scrape.
TYPOS = {
    "erythulose": "erythrulose",
    "phospate": "phosphate",
    "sterate": "stearate",
    "abeitate": "abietate",
    "ofﬁcinale": "officinale",
}

# "Latin name/common name" aliases are cut to the first (INCI) part, but slashes are also
# part of real chemical names ("caprylic/capric triglyceride", "... /vp copolymer").
_SLASH_IS_CHEMISTRY = re.compile(
    r"polymer|triglyceride|caprate|caprylate|acrylate|taurate|esters?\b|glucoside|glycerides"
)

_JUNK_PHRASES = (
    "please be aware",
    "ingredient list",
    "subject to change",
    "clean at sephora",
    "may contain",
    "formulated without",
    "free of",
    "natural origin",
    "naturally derived",
    "refer to the",
    "packaging",
)


@dataclass
class ParsedIngredients:
    ingredients: list[str] = field(default_factory=list)  # canonical tokens, first component
    n_components: int = 0

    @property
    def is_kit(self) -> bool:
        return self.n_components > 1


def _literal_items(raw: str) -> list[str]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)  # stray backslashes in the scrape
        try:
            value = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            return [raw]
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    return [raw]


def _join_fragments(parts: list[str]) -> str:
    """Glue fragments back together; no space when a word was cut mid-way."""
    out = ""
    for part in parts:
        if not out:
            out = part
        elif out[-1].isalpha() and part[:1].islower():
            out += part
        else:
            out += " " + part
    return out


def _split_top_level(text: str) -> list[str]:
    """Split on commas, ignoring commas inside parentheses and in '1,2-hexanediol'."""
    tokens, buf, depth = [], [], 0
    for i, ch in enumerate(text):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            prev = text[i - 1] if i else ""
            nxt = text[i + 1] if i + 1 < len(text) else ""
            if not (prev.isdigit() and nxt.isdigit()):
                tokens.append("".join(buf))
                buf = []
                continue
        buf.append(ch)
    tokens.append("".join(buf))
    return tokens


def _strip_brackets(text: str) -> str:
    """Remove (...) and [...] including nested ones; an unclosed bracket runs to the end."""
    out, depth = [], 0
    for ch in text:
        if ch in "([":
            depth += 1
            out.append(" ")
        elif ch in ")]":
            if depth:
                depth -= 1
            out.append(" ")
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def normalize_token(token: str) -> str | None:
    """Canonical key for one ingredient, or None if it's not an ingredient (junk/footnote)."""
    t = token.strip()
    if not t or t.startswith(_FOOTNOTE_START):
        return None
    t = re.split(r"\.\s", t, maxsplit=1)[0]  # "Tocopherol. *Organic ingredient" -> "Tocopherol"
    t = t.lower().replace("\\", "/")
    if any(p in t for p in _JUNK_PHRASES):
        return None
    t = _PREFIX_LABEL.sub("", t)
    t = _SYMBOLS.sub("", t)
    t = _PERCENT.sub(" ", t)
    t = _strip_brackets(t)
    t = _QUALIFIERS.sub(" ", t)
    t = re.sub(r"\bsunscreen\b", " ", t)
    if _MARKETING.search(t):
        return None
    t = _LETTER_HYPHEN.sub("", t)
    t = re.sub(r"\s*/\s*", "/", t)
    t = _FRENCH_ALIAS.sub("", t)
    t = _SPACES.sub(" ", t).strip(" .,;:-/")
    t = re.sub(r"^and ", "", t)
    if not t or len(t) > 80 or len(t.split()) > 10 or not re.search(r"[a-z]", t):
        return None
    if _WATER.match(t):
        return "water"
    if _FRAGRANCE.match(t):
        return "fragrance"
    t = " ".join(TYPOS.get(w, w) for w in t.split())
    if t in SYNONYMS:
        return SYNONYMS[t]
    return SYNONYMS.get(_strip_alias(t), _strip_alias(t))


def _strip_alias(t: str) -> str:
    """'avena sativa kernel flour/oat kernel flour' -> 'avena sativa kernel flour'."""
    parts = t.split("/")
    if (
        len(parts) > 1
        and not _SLASH_IS_CHEMISTRY.search(t)
        and all(len(p.split()) >= 2 for p in parts)
    ):
        return parts[0]
    return t


def tokenize(text: str) -> list[str]:
    """Comma-separated ingredient text -> ordered, de-duplicated canonical tokens."""
    seen: dict[str, None] = {}
    for raw in _split_top_level(_SPACES.sub(" ", text)):
        if (tok := normalize_token(raw)) is not None:
            seen.setdefault(tok, None)
    return list(seen)


def parse_ingredients(raw: object) -> ParsedIngredients:
    """Parse one raw ``ingredients`` cell from product_info.csv."""
    if not isinstance(raw, str) or not raw.strip():
        return ParsedIngredients()
    components: list[list[str]] = [[]]
    for item in _literal_items(raw):
        if _HEADER.match(item.strip()):
            if components[-1]:
                components.append([])
            continue
        components[-1].append(item)
    lists = [tokenize(_join_fragments(c)) for c in components if c]
    lists = [lst for lst in lists if lst]
    if not lists:
        return ParsedIngredients()
    return ParsedIngredients(ingredients=lists[0], n_components=len(lists))
