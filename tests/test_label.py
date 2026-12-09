import pandas as pd
import pytest

from dewpe.label import read_csv, save_label, tasks

LABELS = ("pos", "neg", "neutral", "off")


@pytest.fixture
def items(tmp_path):
    path = tmp_path / "items.csv"
    pd.DataFrame(
        {"item_id": [1, 2], "label": ["", ""], "reviewed": ["", ""], "why": ["", ""]}
    ).to_csv(path, index=False, encoding="utf-8-sig")
    return path


def test_save_label_marks_reviewed_and_counts(items):
    assert save_label(items, 2, "neg", LABELS) == 1
    assert save_label(items, 2, "pos", LABELS) == 1  # changing your mind overwrites
    g = read_csv(items).set_index("item_id")
    assert g.at[2, "label"] == "pos" and g.at[2, "reviewed"] == "y"
    assert g.at[1, "label"] == ""


def test_save_label_rejects_junk(items):
    with pytest.raises(ValueError):
        save_label(items, 1, "maybe", LABELS)
    with pytest.raises(KeyError):
        save_label(items, 99, "pos", LABELS)


def test_both_tasks_have_pages():
    from dewpe.label import PAGES

    for task in tasks().values():
        page = (PAGES / task.page).read_text(encoding="utf-8")
        assert "__ITEMS__" in page and "/label" in page
