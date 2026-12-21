"""Scatter with a weight for every sample."""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    points = load_results(database)["signal"]["points"]
    x, y, weight = points["x"], points["y"], points["weight"]
    fig = plt.figure(figsize=(6.8, 4.6))
    ax = fig.add_axes([0.135, 0.16, 0.665, 0.752])
    cbax = fig.add_axes([0.845, 0.16, 0.026, 0.752])
    sc = ax.scatter(x, y, c=weight, cmap="viridis", s=21, edgecolors="none", alpha=0.83)
    ax.set(xlabel="Position (mm)", ylabel="Signal (mV)")
    cb = fig.colorbar(sc, cax=cbax)
    cb.set_label("Relative weight")
    return fig
