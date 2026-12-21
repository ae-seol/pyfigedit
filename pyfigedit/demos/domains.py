"""Illustrative 64×64 Ising snapshots at zero field. Original Metropolis simulation.

Critical point after Onsager (1944). https://doi.org/10.1103/PhysRev.65.117
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    states = load_results(database)
    fig, axes = plt.subplots(1, 3, figsize=(8.1, 3.5), layout="none")
    fig.subplots_adjust(left=0.04, right=0.96, top=0.78, bottom=0.135, wspace=0.1)
    for i, ax in enumerate(axes):
        state = states[str(i)]["lattice"]
        ax.set_gid(f"domain_{i}")
        ax.imshow(
            state["spins"],
            vmin=-1.35,
            vmax=1.35,
            cmap="RdBu_r",
            interpolation="nearest",
            gid=f"domain_{i}.spin",
        )
        ax.set_title(
            ("Ordered", "Critical", "Disordered")[i]
            + f"    T* = {float(state['temperature']):.3f}",
            fontsize=9.5,
            loc="left",
            pad=8,
        )
        ax.set(xticks=[], yticks=[])
        ax.spines[:].set_visible(False)
    fig.text(0.04, 0.90, "Spin domains", size=14, weight="bold", color="#183554")
    fig.text(
        0.04,
        0.05,
        "64 × 64 sites   /   Zero field   /   Red +1, blue −1   /   Simulated configurations after 2,400 sweeps",
        size=8,
        color="#516680",
    )
    return fig
