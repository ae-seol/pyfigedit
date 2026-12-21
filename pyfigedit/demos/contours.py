"""A synthetic two-peak field with native XYZ contours and a floor projection."""

import matplotlib.pyplot as plt
from matplotlib.colors import Normalize

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    field = load_results(database)["landscape"]["signal"]
    x, y, z = field["x"], field["y"], field["values"]
    heights = field["levels"]
    fig = plt.figure(figsize=(7.2, 5.35), layout="none")
    ax = fig.add_axes([0.045, 0.075, 0.74, 0.83], projection="3d")
    ax.set_gid("landscape")
    norm = Normalize(vmin=heights[0], vmax=heights[-1])
    contours = ax.contour(x, y, z, levels=heights, cmap="viridis", norm=norm, linewidths=1.65)
    contours.set_gid("landscape.levels")
    floor = ax.contourf(
        x, y, z, levels=heights, offset=-0.45, cmap="viridis", norm=norm, alpha=0.85
    )
    floor.set_gid("landscape.floor")
    ax.set(xlabel="x", ylabel="y", zlabel="Height", zlim=(-0.45, 1.04))
    ax.view_init(elev=26, azim=-64)
    ax.tick_params(labelsize=8)
    bar = fig.colorbar(contours, cax=fig.add_axes([0.85, 0.25, 0.022, 0.5]), ticks=heights[::3])
    bar.set_label("Height (a.u.)", size=9)
    bar.ax.tick_params(labelsize=8)
    fig.text(0.055, 0.925, "3D contours", size=14, weight="bold", color="#183554")
    fig.text(
        0.055,
        0.045,
        "Simulated field   /   Filled contours projected onto the base plane",
        size=8,
        color="#516680",
    )
    return fig
