"""A PyFigEdit tutorial using two numerical tables from Miyanishi (2025).

Data from doi:10.5281/zenodo.17945785, CC BY 4.0.
https://creativecommons.org/licenses/by/4.0/
All sample pairs retained. This plotting program was written for PyFigEdit.
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    traces = load_results(database)["field"]
    fig, ax = plt.subplots(figsize=(7.4, 4.5), layout="none")
    fig.subplots_adjust(left=0.13, right=0.96, top=0.84, bottom=0.22)
    for name in ("DNP", "EPR"):
        data = traces[name]
        ax.plot(data["x"], data["y"], label=name, gid=name)
    ax.set(xlabel="B (T)", ylabel="Signal", title="Field sweep")
    ax.legend(frameon=False)
    fig.text(
        0.055,
        0.017,
        "Redrawn from K. Miyanishi  ·  doi.org/10.5281/zenodo.17945785\n"
        "CC BY 4.0  ·  https://creativecommons.org/licenses/by/4.0/",
        size=7,
        va="bottom",
        color="#516680",
    )
    fig._pyfigedit_gallery_key = "scriptlab"
    return fig
