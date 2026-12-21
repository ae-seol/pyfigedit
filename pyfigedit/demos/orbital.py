"""Hydrogen 3d orbital. A 3D probability density isosurface colored by the sign of the wavefunction."""

import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    atom = load_results(database)["atom"]
    shell = atom["shell"]
    fig = plt.figure(figsize=(6.6, 6.1), layout="none")
    ax = fig.add_axes([0.035, 0.095, 0.93, 0.81], projection="3d")
    ax.set_gid("atom")
    surface = Poly3DCollection(
        shell["points"][shell["faces"]],
        facecolors=shell["rgb"],
        linewidths=0,
        antialiased=False,
        gid="atom.shell",
    )
    ax.add_collection3d(surface, autolim=False)
    ax.set(xlim=(-13.5, 13.5), ylim=(-13.5, 13.5), zlim=(-16, 16))
    ax.set_box_aspect((27, 27, 32), zoom=1.44)
    ax.set(xlabel="x / a₀", ylabel="y / a₀", zlabel="z / a₀")
    ax.tick_params(labelsize=8, pad=1)
    ax.set_axis_off()
    ax.set_proj_type("ortho")
    ax.view_init(elev=19, azim=-51, roll=14)
    fig.text(0.055, 0.923, r"Hydrogen  $3d_{z^2}$", size=14, weight="bold", color="#183554")
    fig.text(0.059, 0.865, "10% of peak probability density", size=8.5, color="#526882")
    fig.text(0.055, 0.045, "Positive phase", color="#2467b9", size=9, weight="bold")
    fig.text(0.295, 0.045, "Negative phase", color="#bd5216", size=9, weight="bold")
    fig.text(0.94, 0.045, "73 × 73 × 73 grid", color="#526882", size=8.5, ha="right")
    return fig
