"""UCI Airfoil Self-Noise. Subset of NASA wind tunnel measurements.

Brooks, Pope & Marcolini (1989). https://doi.org/10.24432/C5VW2C
CC BY 4.0. https://creativecommons.org/licenses/by/4.0/
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    speeds = load_results(database)["noise"]
    fig, ax = plt.subplots(figsize=(7.0, 4.35), layout="none")
    fig.subplots_adjust(left=0.115, bottom=0.235, right=0.95, top=0.79)
    ax.set_gid("noise")
    for label, color in zip(
        sorted(speeds, key=float), ("#1764a8", "#068677", "#ba5238", "#8153a7"), strict=True
    ):
        run = speeds[label]
        ax.plot(
            run["x"],
            run["y"],
            "o-",
            color=color,
            lw=1.35,
            ms=3.6,
            label=f"{label} m/s",
            gid="noise.speed_" + label.replace(".", "_"),
        )
    ax.set(xscale="log", xlabel="Frequency (Hz)", ylabel="Scaled sound pressure level (dB)")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", lw=0.55, color="#dce4ec")
    ax.set_axisbelow(True)
    ax.legend(ncol=2, fontsize=8.5, loc="lower left", frameon=False)
    fig.text(0.06, 0.915, "Airfoil self-noise", fontsize=14, weight="bold", color="#183554")
    fig.text(
        0.06, 0.85, "NACA 0012   /   0° incidence   /   0.3048 m chord", fontsize=9, color="#47617d"
    )
    fig.text(
        0.055,
        0.017,
        "T. Brooks, D. Pope & M. Marcolini  ·  Subset from UCI  ·  doi.org/10.24432/C5VW2C\n"
        "CC BY 4.0  ·  https://creativecommons.org/licenses/by/4.0/",
        size=7,
        va="bottom",
        color="#516680",
    )
    fig._pyfigedit_gallery_key = "airfoil"
    return fig
