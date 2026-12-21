"""Correlations calculated from the red wine subset of UCI Wine Quality.

Cortez, Cerdeira, Almeida, Matos & Reis (2009). https://doi.org/10.24432/C56S3T
CC BY 4.0. https://creativecommons.org/licenses/by/4.0/
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    data = load_results(database)["chemistry"]["pearson"]
    labels = data["labels"]
    fig = plt.figure(figsize=(6.6, 5.6), layout="none")
    ax = fig.add_axes([0.225, 0.265, 0.56, 0.58])
    ax.set_gid("chemistry")
    image = ax.imshow(data["values"], cmap="RdBu_r", vmin=-1, vmax=1, gid="chemistry.pearson")
    ax.set_xticks(range(len(labels)), labels, rotation=35, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    ax.tick_params(length=0, pad=7, labelsize=9)
    bar = fig.colorbar(image, cax=fig.add_axes([0.805, 0.265, 0.024, 0.58]))
    bar.ax.tick_params(labelsize=8)
    bar.set_label("Pearson correlation", fontsize=9)
    fig.text(0.055, 0.92, "Red wine chemistry", fontsize=14, weight="bold", color="#183554")
    fig.text(
        0.055,
        0.017,
        "P. Cortez, A. Cerdeira, F. Almeida, T. Matos & J. Reis  ·  Correlations from UCI\n"
        "doi.org/10.24432/C56S3T  ·  CC BY 4.0  ·  https://creativecommons.org/licenses/by/4.0/",
        size=7,
        va="bottom",
        color="#516680",
    )
    fig._pyfigedit_gallery_key = "wine"
    return fig
