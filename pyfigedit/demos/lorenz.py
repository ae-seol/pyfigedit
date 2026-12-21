"""Simulated trajectory of the Lorenz equations, following Lorenz (1963)."""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    track = load_results(database)["flow"]["orbit"]
    fig = plt.figure(figsize=(6.4, 4.9), layout="none")
    ax = fig.add_axes([0.055, 0.105, 0.89, 0.80], projection="3d")
    ax.set_gid("flow")
    ax.plot(track["x"], track["y"], track["z"], lw=0.78, color="#126493", gid="flow.orbit")
    ax.set(xlabel="x", ylabel="y", zlabel="z")
    ax.tick_params(labelsize=8)
    ax.view_init(elev=23, azim=-54)
    fig.text(0.055, 0.92, "Lorenz attractor", fontsize=14, weight="bold", color="#183554")
    fig.text(0.055, 0.865, "σ = 10     ρ = 28     β = 8/3", fontsize=9, color="#47617d")
    return fig
