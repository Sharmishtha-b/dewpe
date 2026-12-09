"""Shared matplotlib styling: one series hue, recessive grid, neutral text inks.

Static notebook charts are single-series on purpose (no categorical palette to validate);
every chart is paired with a table in the notebook so nothing relies on colour alone.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd

SERIES = "#257de0"  # reference palette, categorical slot 1
SURFACE = "#ffffff"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
REFERENCE = "#999999"  # threshold / reference lines


def style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "axes.edgecolor": GRID,
            "axes.linewidth": 1,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 1,
            "grid.linestyle": "-",
            "axes.axisbelow": True,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.titlecolor": TEXT,
            "axes.labelcolor": TEXT_2,
            "xtick.color": TEXT_2,
            "ytick.color": TEXT,
            "font.size": 10,
            "figure.dpi": 110,
        }
    )


def hbar(values: pd.Series, title: str, xlabel: str = "", fmt: str | None = None):
    """Ranked horizontal bars, largest on top. ``fmt`` labels only the top bar."""
    v = values.sort_values()
    fig, ax = plt.subplots(figsize=(8, 0.32 * len(v) + 1.2))
    ax.barh(v.index.astype(str), v.values, height=0.6, color=SERIES)
    ax.grid(axis="y", visible=False)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    if fmt:
        ax.annotate(
            format(v.iloc[-1], fmt),
            (v.iloc[-1], len(v) - 1),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
            color=TEXT,
        )
    fig.tight_layout()
    return fig, ax


def dot_range(stats: pd.DataFrame, title: str, xlabel: str = ""):
    """Median dot with a p25-p75 line per row. ``stats`` needs columns p25, median, p75."""
    s = stats.sort_values("median")
    y = range(len(s))
    fig, ax = plt.subplots(figsize=(8, 0.34 * len(s) + 1.2))
    ax.hlines(y, s["p25"], s["p75"], color=SERIES, linewidth=2, alpha=0.45)
    ax.scatter(s["median"], y, s=40, color=SERIES, edgecolor=SURFACE, linewidth=2, zorder=3)
    ax.set_yticks(list(y), s.index.astype(str))
    ax.grid(axis="y", visible=False)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    fig.tight_layout()
    return fig, ax


def histogram(values: pd.Series, title: str, xlabel: str, lines: dict[str, float] | None = None):
    """Single-series histogram with optional labelled reference lines."""
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.hist(values, bins=40, color=SERIES, edgecolor=SURFACE, linewidth=1)
    ax.grid(axis="x", visible=False)
    for label, x in (lines or {}).items():
        ax.axvline(x, color=REFERENCE, linewidth=1)
        ax.annotate(
            label,
            (x, ax.get_ylim()[1]),
            xytext=(4, -12),
            textcoords="offset points",
            color=TEXT_2,
            fontsize=9,
        )
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("products")
    fig.tight_layout()
    return fig, ax
