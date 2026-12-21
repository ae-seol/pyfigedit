"""USGS ComCat, 2023. Only events with USGS network, location and magnitude sources.

Public domain USGS data. https://earthquake.usgs.gov/data/comcat/
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    events = load_results(database)["earth"]["quakes"]
    fig = plt.figure(figsize=(8.1, 4.9), layout="none")
    ax = fig.add_axes([0.10, 0.20, 0.737, 0.60])
    ax.set_gid("earth")
    dots = ax.scatter(
        events["x"],
        events["y"],
        s=10 + 25 * (events["magnitude"] - 5.5) ** 2,
        c=events["depth"],
        cmap="viridis",
        alpha=0.85,
        linewidths=0,
        gid="earth.quakes",
    )
    ax.set(
        xlim=(-180, 180),
        ylim=(-90, 90),
        xlabel="Longitude (°)",
        ylabel="Latitude (°)",
        xticks=range(-180, 181, 60),
        yticks=range(-90, 91, 30),
    )
    ax.grid(color="#dce3ec", lw=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(labelsize=8)
    cb = fig.colorbar(dots, cax=fig.add_axes([0.868, 0.2, 0.019, 0.60]))
    cb.set_label("Depth (km)", size=9)
    cb.ax.tick_params(labelsize=8)
    fig.text(0.055, 0.915, "Global seismicity in 2023", size=14, weight="bold", color="#183554")
    fig.text(
        0.055, 0.857, "M ≥ 5.5   /   Marker size increases with magnitude", size=9, color="#47617d"
    )
    fig.text(
        0.055,
        0.039,
        "USGS Earthquake Hazards Program  ·  ComCat subset  ·  doi.org/10.5066/F7MS3QZH  ·  US public domain",
        size=7.5,
        color="#516680",
    )
    fig._pyfigedit_gallery_key = "seismicity"
    return fig
