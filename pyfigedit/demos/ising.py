"""Square-lattice Ising simulation with the exact magnetization of Yang (1952).

Zero applied field, periodic boundaries. Six independent Metropolis chains per point.
https://doi.org/10.1103/PhysRev.85.808 and https://doi.org/10.1103/PhysRev.65.117
"""

import matplotlib.pyplot as plt
import numpy as np

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    samples = load_results(database)["magnetization"]
    fig, ax = plt.subplots(figsize=(7, 4.55), layout="none")
    fig.subplots_adjust(left=0.115, bottom=0.215, right=0.96, top=0.83)
    ax.set_gid("magnetization")
    limit = samples["infinite"]
    ax.plot(
        limit["x"],
        limit["y"],
        color="#233953",
        lw=1.7,
        label="Infinite lattice",
        gid="magnetization.limit",
    )
    for size, color, marker in (("12", "#cf5c25", "o"), ("24", "#007e86", "s")):
        curve = samples[size]
        ax.errorbar(
            curve["x"],
            curve["y"],
            yerr=curve["se"],
            fmt=marker,
            ms=5,
            color=color,
            ecolor=color,
            capsize=2.4,
            label=f"L = {size}",
        )
    ax.axvline(2 / np.arcsinh(1), ls="--", lw=1, color="#697a91", gid="magnetization.tc")
    ax.text(2.30, 0.96, r"$T_c$", color="#475972")
    ax.set(
        xlabel=r"Reduced temperature  $k_B T / J$",
        ylabel=r"Magnetization  $\langle |m| \rangle$",
        xlim=(1.45, 3.46),
        ylim=(-0.04, 1.06),
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, loc="lower left", fontsize=9)
    fig.text(0.06, 0.905, "Ising phase transition", size=14, weight="bold", color="#183554")
    fig.text(
        0.06,
        0.04,
        "Simulation  ·  Six chains per point, ±1 SE  ·  Exact curve after Yang, Phys. Rev. 85, 808 (1952)",
        size=7.3,
        color="#516680",
    )
    return fig
