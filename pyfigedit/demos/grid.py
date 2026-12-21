"""Synthetic example with shared axes, logarithmic ticks and bar groups."""

from matplotlib import pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    fig, ((a, b), (c, d)) = plt.subplots(
        2, 2, figsize=(7.2, 5.6), sharex="col", layout="constrained"
    )
    fig.get_layout_engine().set(w_pad=0.12, h_pad=0.12, wspace=0.1, hspace=0.1)
    panels = load_results(database)
    for i, ax in enumerate((a, c)):
        for j, color in enumerate(("#2F64BD", "#C4503E")):
            key = ["A", "B"][j]
            series = panels["ac"[i]][key]
            ax.plot(series["x"], series["y"], lw=1.8, label=key, color=color)
        ax.set(xscale="log", ylabel="Gain", ylim=(-0.04, 1.08))
        ax.legend(frameon=False, fontsize=8)
    for i, ax in enumerate((b, d)):
        bars = panels["bd"[i]]
        n = bars["A"]["x"]
        ax.bar(n - 0.19, bars["A"]["y"], width=0.38, color="#3965B7", label="A")
        ax.bar(n + 0.19, bars["B"]["y"], width=0.38, color="#EE8750", label="B")
        ax.set(ylabel="Amplitude", ylim=(0, 2.2), xticks=n, xticklabels=list("IJKL"))
    c.set_xlabel("Frequency (Hz)")
    d.set_xlabel("Sample")
    for name, ax in zip(["(a)", "(b)", "(c)", "(d)"], [a, b, c, d]):
        ax.text(-0.17, 1.04, name, transform=ax.transAxes, weight="bold")
        ax.spines[["right", "top"]].set_visible(False)
        ax.tick_params(labelsize=8)
    return fig
