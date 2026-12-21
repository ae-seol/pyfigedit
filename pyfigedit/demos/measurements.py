"""Synthetic calibration traces. The read-only database is a temporary copy."""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite", span=1.0):
    """Plot both sensors. Span scales the width of the illustrative bands."""
    data = load_results(database)["response"]
    print(f"SQLite query - {len(data['a']['x'])} samples")
    fig, ax = plt.subplots(figsize=(6.1, 3.7), layout="constrained")
    ax.set_gid("response")
    for key, hue, name in (("a", "#305BAC", "Sensor A"), ("b", "#C25B32", "Sensor B")):
        series = data[key]
        t, y = series["x"], series["y"]
        delta = span * series["sigma"]
        ax.fill_between(t, y - delta, y + delta, color=hue, alpha=0.2, lw=0, gid=f"band_{key}")
        ax.plot(t, y, color=hue, lw=1.7, label=name, gid=f"trace_{key}")
    ax.annotate(
        "Input on",
        xy=(1.5, 0.1),
        xytext=(30, 44),
        textcoords="offset points",
        arrowprops={"arrowstyle": "->"},
        color="#35435B",
        fontsize=9,
        gid="onset",
    )
    ax.set(xlim=(0, 12), ylim=(-0.1, 1.18), xlabel="Elapsed time (s)", ylabel="Response (V)")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#E5E8EF", lw=0.6)
    ax.set_axisbelow(True)
    ax.legend(loc="lower right", frameon=False)
    return fig
