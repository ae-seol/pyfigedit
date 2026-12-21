"""Synthetic conversion measurements with a time annotation."""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    table = load_results(database)["conversion"]
    fig, ax = plt.subplots(figsize=(6.3, 3.95))
    fig.subplots_adjust(left=0.14, bottom=0.17, right=0.95, top=0.90)
    for key, color in [("Control", "#37486C"), ("Sample", "#D75C41")]:
        ax.plot(
            table[key]["x"],
            table[key]["y"],
            color=color,
            linewidth=1.7,
            marker="o",
            markerfacecolor="white",
            markeredgewidth=1.5,
            label=key,
        )
    ax.set(xlabel="Time (min)", ylabel="Conversion (%)", ylim=(0, 100), xlim=(-1, 61))
    ax.spines[["right", "top"]].set_visible(False)
    ax.annotate(
        "30 min",
        xy=(table["Sample"]["x"][6], table["Sample"]["y"][6]),
        xytext=(15, 89),
        fontsize=9,
        arrowprops={"arrowstyle": "->", "color": "#525E6C"},
    )
    ax.legend(loc="lower right", frameon=False)
    return fig
