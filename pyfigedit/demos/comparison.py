"""Synthetic pump–probe maps for comparing axes and scalar colour ranges.

The analytic curves and arbitrary amplitudes are for testing layout changes.
No measured, published or digitized data are used.
"""

import numpy as np
from matplotlib import pyplot as plt
from matplotlib.colors import Normalize

from pyfigedit import load_results


def make_figure(database="results.sqlite", gain=1.0):
    """Compare two simulated responses, with a common calibrated colour range."""
    fig = plt.figure(figsize=(180 / 25.4, 77 / 25.4), layout="none", dpi=144)
    a = fig.add_axes([0.09, 0.195, 0.351, 0.66], label="Condition A")
    b = fig.add_axes([0.503, 0.195, 0.351, 0.66], label="Condition B", sharex=a, sharey=a)
    b.tick_params(labelleft=False)
    cax = fig.add_axes([0.88, 0.195, 0.014, 0.66])
    data = load_results(database)
    signals = [data["panel_1"]["response"]["values"], gain * data["panel_2"]["response"]["values"]]
    maximum = max(float(np.max(np.abs(s))) for s in signals)
    norm = Normalize(vmin=-maximum, vmax=maximum)
    for i, (ax, values) in enumerate(zip((a, b), signals)):
        ax.set_gid("panel_" + str(i + 1))
        image = ax.imshow(
            values,
            extent=(-0.3, 2.1, 1.72, 1.92),
            origin="lower",
            interpolation="nearest",
            cmap="RdBu_r",
            norm=norm,
            aspect="auto",
            gid="response_" + str(i + 1),
        )
        ax.set_title(ax.get_label(), fontsize=9, loc="left", color="#192535", pad=10)
        ax.set(xlabel="Delay (ps)", xlim=(-0.25, 2), xticks=np.arange(0, 2.1, 0.5))
        ax.set_yticks(np.arange(1.72, 1.921, 0.04))
        ax.tick_params(labelsize=7.8, length=3, width=0.7, colors="#202938")
        ax.xaxis.label.set(size=8.5, color="#202938")
        for spine in ax.spines.values():
            spine.set_linewidth(0.68)
    a.set_ylabel("Photon energy (eV)", size=8.5, color="#202938")
    scale = fig.colorbar(image, cax=cax)
    scale.set_label("ΔA (mOD)", size=8.5, color="#202938")
    scale.ax.tick_params(labelsize=7.8, length=3, width=0.7, colors="#202938")
    scale.outline.set_linewidth(0.65)
    return fig
