"""Synthetic example. No experimental data are used."""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    """A spectrum and a signed field map, with a reproducible noise sample."""
    data = load_results(database)
    spectra_data = data["spectra"]
    z = data["map"]["field"]["values"]
    fig = plt.figure(figsize=(180 / 25.4, 97 / 25.4), layout="none", dpi=140)
    spectra = fig.add_axes([0.093, 0.186, 0.351, 0.615])
    field = fig.add_axes([0.552, 0.186, 0.319, 0.615])
    scale = fig.add_axes([0.889, 0.186, 0.016, 0.615])
    ink = "#202938"
    for x, tag, title in [
        (0.093, "(a)", "Resonance spectra"),
        (0.552, "(b)", "Field distribution"),
    ]:
        fig.text(x - 0.069, 0.892, tag, size=11, weight="bold", color=ink, va="center")
        fig.text(x, 0.892, title, size=11, weight="bold", color=ink, va="center")

    palette = ["#2C61C9", "#00988D", "#EB7042"]
    for i, color in enumerate(palette):
        series = spectra_data[str(i + 1)]
        spectra.plot(series["x"], series["y"], color=color, label=f"Mode {i + 1}", lw=1.5)
    spectra.set(xlim=(0, 10), ylim=(0, 1.14), xlabel="Frequency (THz)", ylabel="Intensity (a.u.)")
    spectra.set_axisbelow(True)
    spectra.grid(axis="y", linewidth=0.55, color="#DCE2EB")
    spectra.spines[["top", "right"]].set_visible(False)
    spectra.legend(loc="upper right", frameon=False, fontsize=8.4, handlelength=2)

    field_map = field.imshow(
        z,
        extent=(-3, 3, -3, 3),
        origin="lower",
        aspect="auto",
        cmap="RdBu_r",
        vmin=-1,
        vmax=1,
        interpolation="bilinear",
    )
    field.set(xlabel="x (µm)", ylabel="y (µm)", xticks=[-2, 0, 2], yticks=[-2, 0, 2])
    bar = fig.colorbar(field_map, cax=scale, ticks=[-1, -0.5, 0, 0.5, 1])
    bar.outline.set_linewidth(0.55)

    for a in (spectra, field, scale):
        a.tick_params(which="major", width=0.75, length=3, colors=ink, labelsize=8.3)
        for spine in a.spines.values():
            spine.set_color(ink)
            spine.set_linewidth(0.75)
        for label in (a.xaxis.label, a.yaxis.label):
            label.set_fontsize(9.3)
            label.set_color(ink)
    return fig
