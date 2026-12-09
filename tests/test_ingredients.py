import pytest

from dewpe.clean.ingredients import normalize_token, parse_ingredients, tokenize


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Water/Aqua/Eau", "water"),
        ("Aqua (Water, Eau)", "water"),
        ("water\\aqua\\eau", "water"),
        ("Fragrance (Parfum)", "fragrance"),
        ("Parfum/Fragrance", "fragrance"),
        ("Rosa Canina (Rose Hip) Fruit Oil", "rosa canina fruit oil"),
        ("Pyrus Malus (Apple (Fruit)) Fruit Extract", "pyrus malus fruit extract"),
        ("Titanium Dioxide 3.15% Sunscreen", "titanium dioxide"),
        ("Coco-Glucoside", "cocoglucoside"),
        ("Sodi-um Hyaluronate", "sodium hyaluronate"),
        ("PEG-100 Stearate", "peg-100 stearate"),
        ("1,2-Hexanediol", "1,2-hexanediol"),
        ("Organic Aloe Barbadensis Leaf Juice*", "aloe barbadensis leaf juice"),
        ("Alcohol Denat.", "alcohol denat"),
        ("Saccharum Officinarum Extract/Extrait de Canne a Sucre", "saccharum officinarum extract"),
        ("Inactive Ingredients: Glycerin", "glycerin"),
    ],
)
def test_normalize_token(raw, expected):
    assert normalize_token(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "*Certified Organic",
        "",
        "Please be aware that ingredient lists may change",
        "helps moisturize and calm irritated areas of skin",
    ],
)
def test_junk_tokens_are_dropped(raw):
    assert normalize_token(raw) is None


def test_tokenize_respects_parens_and_numeric_commas():
    text = "Water (Aqua, Eau), 1,2-Hexanediol, Glycerin, Glycerin"
    assert tokenize(text) == ["water", "1,2-hexanediol", "glycerin"]


def test_tokenize_cuts_trailing_footnote():
    assert tokenize("Squalane, Tocopherol. *Organic ingredient") == ["squalane", "tocopherol"]


def test_parse_single_string_list():
    p = parse_ingredients("['Water, Glycerin, Niacinamide']")
    assert p.ingredients == ["water", "glycerin", "niacinamide"]
    assert not p.is_kit


def test_parse_rejoins_fragments_cut_mid_word():
    p = parse_ingredients("['Water, Vitis Vinif', 'era (Grape) Seed Oil, Glycerin']")
    assert p.ingredients == ["water", "vitis vinifera seed oil", "glycerin"]


def test_parse_kit_keeps_first_component():
    raw = "['Step 1:', 'Water, Glycolic Acid', 'Step 2:', 'Water, Shea Butter']"
    p = parse_ingredients(raw)
    assert p.is_kit and p.n_components == 2
    assert p.ingredients == ["water", "glycolic acid"]


@pytest.mark.parametrize("raw", [None, "", float("nan")])
def test_parse_missing(raw):
    p = parse_ingredients(raw)
    assert p.ingredients == [] and not p.is_kit


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Avena Sativa Kernel Flour/Oat Kernel Flour", "avena sativa kernel flour"),
        ("Oat Kernel Flour", "avena sativa kernel flour"),
        ("Erythulose", "erythrulose"),
        ("Caprylic/Capric Triglyceride", "caprylic/capric triglyceride"),  # chemistry, keep
        (
            "Ammonium Acryloyldimethyltaurate/VP Copolymer",
            "ammonium acryloyldimethyltaurate/vp copolymer",
        ),
        ("Candelilla Cera/Euphorbia Cerifera Wax", "euphorbia cerifera wax"),
    ],
)
def test_name_variants_and_typos(raw, expected):
    assert normalize_token(raw) == expected
