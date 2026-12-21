"""Synthetic analysis. Freeze this once to keep only the panel-level summaries."""
import numpy as np
from matplotlib import pyplot as plt


def plot(seed=417):
    # The renderer produced by freeze never repeats these operations.
    time = np.linspace(0, 12, 121)
    reference = 1.4 * np.exp(-time / 5.5)
    response = reference + .23 * np.exp(-((time - 5.2) / .86) ** 2)
    raw = response + np.random.default_rng(seed).normal(0, .14, (64, len(time)))
    mean = raw.mean(axis=0)
    se = raw.std(axis=0, ddof=1) / np.sqrt(raw.shape[0])
    residual = mean - reference

    fig, (ax, delta) = plt.subplots(
        2, 1, figsize=(5.8, 4.2), sharex=True, height_ratios=[1.8, 1], layout="none"
    )
    fig.subplots_adjust(left=.16, bottom=.15, top=.91, right=.96, hspace=.48)
    ax.set_gid("response")
    delta.set_gid("residual")
    ax.set_title("(a)  Recorded signal", loc="left", fontsize=10, weight="bold")
    ax.plot(time, mean, color="#2358AB", gid="response.mean", label="Mean", lw=1.45)
    ax.fill_between(time, mean-se, mean+se, color="#2358AB", alpha=.22, lw=0,
                    gid="response.se", label=r"$\pm 1$ SE")
    ax.plot(time, reference, color="#B84B27", gid="response.reference", label="Reference", ls="--")
    ax.legend(frameon=False, fontsize=8)
    ax.set(ylabel="Signal (mV)", xlim=(0,12))
    ax._pyfigedit_units = ("s","mV")
    delta.set_title("(b)  Difference from reference", loc="left", fontsize=10, weight="bold")
    delta.scatter(time, residual, s=7, color="#117D70", gid="residual.difference")
    delta.set(xlabel="Time (s)",ylabel=r"$\Delta V$ (mV)")
    for panel in (ax, delta):
        panel.spines[["top","right"]].set_visible(False)
        panel.tick_params(labelsize=8)
    return fig
