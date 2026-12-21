"""Palmer penguins, 2007–2009. Complete bill and flipper measurements only.

Gorman, Williams & Fraser (2014), doi:10.1371/journal.pone.0090081.
Horst, Hill & Gorman, palmerpenguins. CC0. https://allisonhorst.github.io/palmerpenguins/
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    groups = load_results(database)["morphology"]
    fig = plt.figure(figsize=(7.0, 5.1), layout="none")
    ax = fig.add_axes([0.04, 0.17, 0.73, 0.73], projection="3d")
    ax.set_gid("morphology")
    for name, color in (("Adelie", "#2672b8"), ("Chinstrap", "#e67036"), ("Gentoo", "#058374")):
        data = groups[name]
        ax.scatter(
            data["x"],
            data["y"],
            data["z"],
            color=color,
            s=15,
            alpha=0.78,
            linewidth=0,
            label=name,
            gid="morphology." + name,
        )
    ax.set(xlabel="Bill length (mm)", ylabel="Bill depth (mm)", zlabel="Flipper length (mm)")
    ax.view_init(elev=22, azim=-64)
    ax.tick_params(labelsize=8)
    ax.legend(loc="upper left", bbox_to_anchor=(1.045, 0.9), frameon=False, fontsize=9)
    fig.text(0.055, 0.92, "Palmer penguins", fontsize=14, weight="bold", color="#183554")
    fig.text(
        0.055,
        0.045,
        "Palmer LTER & K. Gorman  ·  Complete cases  ·  doi.org/10.5281/zenodo.3960218  ·  CC0",
        fontsize=7.5,
        color="#516680",
    )
    fig._pyfigedit_gallery_key = "penguins"
    return fig
