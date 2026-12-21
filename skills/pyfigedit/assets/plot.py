"""Editable XY figure. Pass measured arrays directly or stage x and y in an NPZ."""

import matplotlib.pyplot as plt
import numpy as np


def make_figure(x, y, *, reference=None, x_label="x", y_label="y", label="Signal"):
    """Plot a trace in acquisition order, preserving gaps and masks."""
    x, y = np.asanyarray(x), np.asanyarray(y)
    if x.ndim != 1 or x.shape != y.shape:
        raise ValueError("Expected x and y to be one-dimensional arrays of equal length.")
    fig, ax = plt.subplots(figsize=(88 / 25.4, 61 / 25.4), layout="constrained")
    ax.set_gid("response")
    ax.set_label("Response")
    ax.plot(x, y, gid="signal", label=label, color="#165EAD", lw=1.25)
    if reference is not None:
        if np.shape(reference) != x.shape:
            raise ValueError("The reference must use the same sample positions.")
        ax.plot(x, reference, gid="reference", label="Reference", color="#B44414", lw=1, ls="--")
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8).set_gid("series-key")
    return fig
