"""Two idealized point sources. The field is a simulation in arbitrary units."""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    field = load_results(database)["field"]["wave"]
    fig = plt.figure(figsize=(6.8, 4.9), layout="none")
    ax = fig.add_axes([0.03, 0.10, 0.79, 0.81], projection="3d")
    ax.set_gid("field")
    surface = ax.plot_surface(
        field["x"],
        field["y"],
        field["z"],
        cmap="viridis",
        linewidth=0,
        rstride=1,
        cstride=1,
        antialiased=True,
        gid="field.wave",
    )
    ax.set(xlabel="x", ylabel="y", zlabel="Amplitude")
    ax.view_init(elev=36, azim=-64)
    ax.tick_params(labelsize=8)
    bar = fig.colorbar(surface, cax=fig.add_axes([0.848, 0.24, 0.022, 0.52]))
    bar.ax.tick_params(labelsize=8)
    fig.text(0.055, 0.92, "Wave interference", fontsize=14, weight="bold", color="#183554")
    return fig
