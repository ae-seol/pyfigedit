"""Synthetic spectra and a synthetic spatial intensity map.

All units and numerical parameters illustrate the editor; there are no
measurements or digitized paper figures in this example.
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite", gain=1.0):
    """Change gain and rerun to see how an automatic y range follows the data."""
    fig = plt.figure(figsize=(180 / 25.4, 84 / 25.4), layout="none", dpi=140)
    signal = fig.add_axes([0.088, 0.183, 0.408, 0.677], label="Spectra")
    image = fig.add_axes([0.593, 0.183, 0.316, 0.677], label="Spatial map")
    scale = fig.add_axes([0.925, 0.183, 0.013, 0.677])
    signal.set_gid("spectra")
    image.set_gid("map")
    ink = "#202634"

    data = load_results(database)
    for i, (label, color, style) in enumerate(
        [("Site 1", "#245AB4", "-"), ("Site 2", "#CC5928", "--")]
    ):
        series = data["spectra"][str(i + 1)]
        energy, values = series["x"], series["y"]
        signal.plot(
            energy,
            gain * values,
            label=label,
            gid="site_" + str(i + 1),
            color=color,
            lw=1.35,
            linestyle=style,
        )
    signal.set(xlim=(1.38, 1.76), xlabel="Photon energy (eV)", ylabel="Intensity (a.u.)")
    signal.set_axisbelow(True)
    signal.spines[["top", "right"]].set_visible(False)
    signal.legend(
        loc="lower right",
        bbox_to_anchor=(1.0, 1.035),
        frameon=False,
        ncol=2,
        handlelength=2.4,
        borderaxespad=0,
        fontsize=8,
        columnspacing=1.6,
    )
    field = data["map"]["field"]["values"]
    field_map = image.imshow(
        field,
        extent=(-3, 3, -3, 3),
        origin="lower",
        cmap="magma",
        vmin=0,
        vmax=1,
        interpolation="nearest",
        gid="intensity",
    )
    image.set(xlabel="x (µm)", ylabel="y (µm)", xticks=[-2, 0, 2], yticks=[-2, 0, 2])
    bar = fig.colorbar(field_map, cax=scale, ticks=[0, 0.25, 0.5, 0.75, 1])
    bar.outline.set_linewidth(0.55)
    for ax in (signal, image, scale):
        ax.tick_params(labelsize=7.6, colors=ink, length=3, width=0.65)
        for spine in ax.spines.values():
            spine.set_linewidth(0.7)
            spine.set_color(ink)
        for axis in (ax.xaxis, ax.yaxis):
            axis.label.set(size=8.5, color=ink)
    return fig
