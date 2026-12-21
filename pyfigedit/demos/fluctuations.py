"""Relative pressure and volume fluctuations calculated from three time series.

Konidena et al. (2026), https://doi.org/10.5281/zenodo.19976611
Paper https://doi.org/10.1103/66pp-4rdj. CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    data = load_results(database)
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(7.2, 5.45), layout="none")
    fig.subplots_adjust(left=0.138, right=0.957, top=0.78, bottom=0.175, hspace=0.2)
    for ax, key in zip(axes, ("pressure", "packing"), strict=True):
        ax.set_gid(key)
        for st, color in (("120", "#c94c36"), ("20", "#217e89"), ("0.0125", "#264996")):
            line = data[key][st]
            ax.plot(
                line["x"],
                line["y"],
                lw=0.95,
                label="St = " + st,
                color=color,
                gid=key + ".st_" + st.replace(".", "_"),
            )
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=8)
        ax.set_xlim(0, 4)
    axes[0].set_ylabel(r"$P/\overline{P} - 1$")
    axes[0].legend(frameon=False, fontsize=9, ncol=3, loc="lower left", bbox_to_anchor=(0, 1.01))
    axes[1].set(ylabel=r"$\phi/\overline{\phi} - 1$", xlabel=r"Accumulated strain  $\dot{\gamma}t$")
    fig.text(
        0.055, 0.916, "Pressure and packing fluctuations", size=14, weight="bold", color="#183554"
    )
    fig.text(
        0.055,
        0.017,
        "Konidena, Tapia, Khodabakhshi, Guazzelli, Aussillous & Vowinckel  ·  Normalized series\n"
        "doi.org/10.5281/zenodo.19976611  ·  CC BY 4.0  ·  https://creativecommons.org/licenses/by/4.0/",
        size=7,
        va="bottom",
        color="#516680",
    )
    fig._pyfigedit_gallery_key = "fluctuations"
    return fig
