"""Independent cubic moment-curve illustration with sections at constant x."""

import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    model = load_results(database)["moment"]
    points = model["curve"]["xyz"]
    fig = plt.figure(figsize=(7.1, 5.9), layout="none")
    ax = fig.add_axes([0.035, 0.14, 0.77, 0.72], projection="3d", computed_zorder=False)
    ax.set_gid("moment")
    for side, color in [("lower", "#377eba"), ("upper", "#1dafa2")]:
        faces = points[model[side]["triangles"]]
        shell = Poly3DCollection(
            faces,
            facecolors=color,
            edgecolors=color,
            linewidths=0.22,
            alpha=0.34,
            zorder=1,
            gid="moment." + side,
        )
        ax.add_collection3d(shell, autolim=False)
    for i in range(3):
        key = "section" + str(i)
        ax.plot(
            *model[key]["xyz"].T,
            lw=1.6,
            color="#dc7724",
            label="Sections" if i == 0 else "_nolegend_",
            gid="moment." + key,
            zorder=3,
        )
    ax.plot(*points.T, color="#233e73", lw=2.8, label="Curve", gid="moment.curve", zorder=5)
    ax.plot(
        *points[[0, -1]].T,
        color="#10645d",
        lw=1.5,
        linestyle="--",
        label="Chord",
        gid="moment.chord",
        zorder=4,
    )
    for index, key in [(0, "start"), (-1, "end")]:
        ax.plot(
            *points[[index]].T,
            color="#233e73",
            marker="o",
            markersize=5,
            linestyle="none",
            gid="moment." + key,
            zorder=6,
        )
    ax.set(xlim=(0, 1), ylim=(0, 1), zlim=(0, 1), xlabel="x", ylabel="y", zlabel="z")
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=32, azim=-15)
    ax.tick_params(labelsize=8, pad=1)
    ax.legend(loc="upper left", bbox_to_anchor=(1.03, 0.90), frameon=False, fontsize=9)
    fig.text(0.055, 0.926, "Moment curve and convex hull", size=14, weight="bold", color="#183554")
    fig.text(
        0.055,
        0.872,
        "61 samples of (t, t², t³)   /   Sections at x = 0.23, 0.49, 0.77",
        size=9,
        color="#47617d",
    )
    fig.text(
        0.055,
        0.038,
        "PyFigEdit calculation   /   Model context · Kovtoniuk et al. (2026), 10.1103/pknl-24xd",
        size=7.5,
        color="#526882",
    )
    return fig
