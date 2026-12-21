"""A closed three-dimensional trefoil tube. Original parametric geometry."""

import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    data = load_results(database)["knot"]["tube"]
    fig = plt.figure(figsize=(6.9, 5.7), layout="none")
    ax = fig.add_axes([0.03, 0.06, 0.94, 0.86], projection="3d")
    ax.set_gid("knot")
    tube = Poly3DCollection(
        data["points"][data["faces"]],
        facecolors=data["rgb"],
        linewidths=0,
        antialiased=False,
        gid="knot.tube",
    )
    ax.add_collection3d(tube, autolim=False)
    ax.set(xlim=(-3.5, 3.5), ylim=(-3.9, 3.1), zlim=(-1.9, 1.9))
    ax.set_box_aspect((7, 7, 3.8), zoom=1.18)
    ax.set(xlabel="x", ylabel="y", zlabel="z")
    ax.tick_params(labelsize=8, pad=1)
    ax.set_axis_off()
    ax.view_init(elev=58, azim=-65)
    fig.text(0.055, 0.922, "Trefoil knot", size=14, weight="bold", color="#183554")
    fig.text(
        0.055,
        0.042,
        "Closed tube    /    8,448 quadrilateral faces    /    Parametric geometry",
        size=8,
        color="#526882",
    )
    return fig
