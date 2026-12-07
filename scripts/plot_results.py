"""Draw the README result charts into docs/img/ from the evaluation run of 3 November 2026.

The numbers are the aggregate metrics `glassmap.evaluate` wrote for each run on the 76 gold lines
(they are in ui/data.js `runs` when the UI is built from the real data). Only the aggregates are
kept here; the gold lines and the catalogue are organiser data and are not in this repo.

    python3 scripts/plot_results.py      # needs matplotlib
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parent.parent / "docs" / "img"
GLASS, BASE = "#257de0", "#f47230"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

# (label, kind, line accuracy, cost per line in USD)
RUNS = [
    ("Keyword search (B0)", "baseline", 0.2237, 0.0),
    ("Hybrid search (B1)", "baseline", 0.2632, 0.0),
    ("Glass, gpt-5.4-nano, prompt v2", "glass", 0.3289, 0.0024),
    ("Glass, gpt-5.4-nano", "glass", 0.3421, 0.0023),
    ("Team's rules mapper (Bdet)", "baseline", 0.3816, 0.0),
    ("Glass, gpt-5.4", "glass", 0.4868, 0.0141),
    ("Glass, gpt-5.5", "glass", 0.4868, 0.0524),
    ("Glass, gpt-5.4, prompt v2", "glass", 0.5000, 0.0151),
]


def style(ax: plt.Axes) -> None:
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK2, length=0)


def accuracy_chart() -> None:
    fig, ax = plt.subplots(figsize=(8.5, 4.4), dpi=160)
    y = range(len(RUNS))
    for i, (_, kind, acc, _) in enumerate(RUNS):
        ax.barh(
            i,
            acc * 100,
            height=0.62,
            color=GLASS if kind == "glass" else BASE,
            edgecolor="white",
            linewidth=2,
        )
        ax.text(acc * 100 + 0.8, i, f"{acc:.0%}", va="center", color=INK, fontsize=9)
    ax.set_yticks(list(y), [r[0] for r in RUNS], color=INK, fontsize=9)
    ax.set_xlim(0, 60)
    ax.set_xlabel("Line accuracy on 76 gold tender lines (%)", color=INK2, fontsize=9)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style(ax)
    ax.legend(
        handles=[
            plt.Rectangle((0, 0), 1, 1, color=GLASS),
            plt.Rectangle((0, 0), 1, 1, color=BASE),
        ],
        labels=["Glass (retrieve, then LLM judge)", "Baseline"],
        frameon=False,
        loc="lower right",
        fontsize=9,
        labelcolor=INK,
    )
    ax.set_title(
        "Glass against the baselines",
        loc="left",
        color=INK,
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(OUT / "results-accuracy.png", facecolor="white")


def cost_chart() -> None:
    glass = [r for r in RUNS if r[1] == "glass"]
    fig, ax = plt.subplots(figsize=(8.5, 4.0), dpi=160)
    ax.scatter(
        [r[3] * 100 for r in glass],
        [r[2] * 100 for r in glass],
        s=70,
        color=GLASS,
        edgecolor="white",
        linewidth=2,
        zorder=3,
    )
    offsets = {
        "Glass, gpt-5.4": (8, -12),
        "Glass, gpt-5.4, prompt v2": (8, 6),
        "Glass, gpt-5.4-nano": (8, 4),
        "Glass, gpt-5.4-nano, prompt v2": (8, -12),
        "Glass, gpt-5.5": (-8, -30),
    }
    for label, _, acc, cost in glass:
        dx, dy = offsets[label]
        ax.annotate(
            f"{label.removeprefix('Glass, ')}: {acc:.0%}, ${cost:.4f}",
            (cost * 100, acc * 100),
            textcoords="offset points",
            xytext=(dx, dy),
            ha="right" if dx < 0 else "left",
            fontsize=8.5,
            color=INK,
        )
    ax.axhline(38.16, color=INK2, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(0.2, 38.9, "team's rules mapper: 38%", color=INK2, fontsize=8.5)
    ax.set_xscale("log")
    ax.set_xticks([0.2, 0.5, 1, 2, 5], ["0.2", "0.5", "1", "2", "5"])
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_xlim(0.15, 8)
    ax.set_ylim(25, 56)
    ax.set_xlabel(
        "LLM cost per tender line (US cents, log scale)", color=INK2, fontsize=9
    )
    ax.set_ylabel("Line accuracy (%)", color=INK2, fontsize=9)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style(ax)
    ax.set_title(
        "Accuracy against cost: gpt-5.5 cost 3.7x gpt-5.4 for the same 49%",
        loc="left",
        color=INK,
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(OUT / "results-cost.png", facecolor="white")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    accuracy_chart()
    cost_chart()
    print("wrote", OUT / "results-accuracy.png", OUT / "results-cost.png")
