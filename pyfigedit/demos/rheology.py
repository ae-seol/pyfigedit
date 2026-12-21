"""Regrouped numerical results for dense frictional suspensions.

Konidena et al. (2026), https://doi.org/10.5281/zenodo.19976611
Paper https://doi.org/10.1103/66pp-4rdj. CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    data = load_results(database)
    fig, axes = plt.subplots(1, 2, figsize=(8.1, 4.2), layout="none")
    fig.subplots_adjust(left=0.095, right=0.965, top=0.79, bottom=0.245, wspace=0.35)
    for ax, key in zip(axes, ("packing", "sliding"), strict=True):
        ax.set_gid(key)
        for mu, color, marker in (
            ("0.15", "#145baf", "o"),
            ("0.5", "#dc5e31", "s"),
            ("0.8", "#007c78", "^"),
        ):
            values = data[key][mu]
            ax.scatter(
                values["x"],
                values["y"],
                s=24,
                label=mu,
                marker=marker,
                color=color,
                alpha=0.88,
                gid=key + ".mu_" + mu.replace(".", "_"),
            )
        ax.set_xscale("log")
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=8.5)
    axes[0].set(xlabel=r"Viscous number  $J$", ylabel=r"Volume fraction  $\phi$")
    axes[1].set(xlabel=r"Stokes number  $St$", ylabel=r"Sliding fraction  $\Xi$")
    axes[0].legend(frameon=False, fontsize=8, title=r"$\mu_f$", loc="lower left")
    fig.text(0.05, 0.90, "Dense frictional suspensions", size=14, weight="bold", color="#183554")
    fig.text(
        0.055,
        0.017,
        "Konidena, Tapia, Khodabakhshi, Guazzelli, Aussillous & Vowinckel  ·  Regrouped simulations\n"
        "doi.org/10.5281/zenodo.19976611  ·  CC BY 4.0  ·  https://creativecommons.org/licenses/by/4.0/",
        size=7,
        va="bottom",
        color="#516680",
    )
    fig._pyfigedit_gallery_key = "rheology"
    return fig
