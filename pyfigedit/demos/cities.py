"""Urban share of population, 1960–2024. Definitions vary across countries.

UN Population Division via World Bank WDI. https://data.worldbank.org/indicator/SP.URB.TOTL.IN.ZS
CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    countries = load_results(database)["urban"]
    fig, ax = plt.subplots(figsize=(7.4, 4.5), layout="none")
    fig.subplots_adjust(left=0.11, right=0.945, top=0.775, bottom=0.205)
    ax.set_gid("urban")
    for key, label, color in (
        ("KOR", "Korea, Rep.", "#1457ad"),
        ("JPN", "Japan", "#ce4936"),
        ("BRA", "Brazil", "#008573"),
        ("IND", "India", "#77509e"),
    ):
        row = countries[key]
        ax.plot(row["x"], row["y"], lw=2, color=color, label=label, gid="urban." + key)
    ax.set(xlabel="Year", ylabel="Urban population (%)", xlim=(1960, 2024), ylim=(0, 100))
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#dde3eb", lw=0.65)
    ax.set_axisbelow(True)
    ax.legend(loc="lower right", ncol=2, frameon=False, fontsize=8.5)
    fig.text(0.055, 0.915, "Urban population share", size=14, weight="bold", color="#183554")
    fig.text(
        0.055,
        0.855,
        "1960–2024   /   National definitions of urban areas vary",
        size=9,
        color="#47617d",
    )
    fig.text(
        0.055,
        0.017,
        "UN Population Division via World Bank WDI  ·  Four-country subset of SP.URB.TOTL.IN.ZS\n"
        "datacatalog.worldbank.org/public-licenses  ·  CC BY 4.0  ·  https://creativecommons.org/licenses/by/4.0/",
        size=7,
        va="bottom",
        color="#516680",
    )
    fig._pyfigedit_gallery_key = "cities"
    return fig
