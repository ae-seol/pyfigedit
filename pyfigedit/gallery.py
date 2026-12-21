"""Human-readable sources for the gallery, project source and copied figures."""

from __future__ import annotations

import textwrap

LICENSES = {
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "USGS public domain": "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
}
THREE_D = {"wave", "lorenz", "penguins", "contours", "trefoil", "orbital", "hull"}


def source(by, authors, title, note, *, data="", paper="", license="", research=True):
    return {
        "by": by,
        "authors": authors,
        "title": title,
        "note": note,
        "data": data,
        "paper": ("https://doi.org/" + paper) if paper else "",
        "license": license,
        "terms": LICENSES.get(license, ""),
        "research": research,
    }


PHYSICS = dict(
    by="Konidena et al. (2026)",
    authors="S. Konidena, F. Tapia, A. Khodabakhshi, É. Guazzelli, P. Aussillous & B. Vowinckel",
    title="Tangential Forces Govern the Viscous-Inertial Transition in Dense Frictional Suspensions",
    data="https://doi.org/10.5281/zenodo.19976611",
    paper="10.1103/66pp-4rdj",
    license="CC BY 4.0",
)
CREDITS = {
    "scriptlab": source(
        "Miyanishi (2025)",
        "Koichiro Miyanishi",
        "Overtone Rabi oscillation of optically polarized triplet electron spins and nuclear hyperpolarization in powder",
        "Figure 6 data, PHPT_mag_ISE.txt and PHPT_mag_EPR.txt. All 14 DNP and 29 EPR pairs retained. Original PyFigEdit two-line plot and alternative styling.",
        data="https://doi.org/10.5281/zenodo.17945785",
        paper="10.1103/df6v-ml76",
        license="CC BY 4.0",
    ),
    "hull": source(
        "Kovtoniuk et al. (2026)",
        "V. S. Kovtoniuk, M. Bohmann & A. A. Semenov (model reference)",
        "Nonclassical photocounting statistics with a single on-off detector",
        "PyFigEdit independently calculated the cubic curve, 118 faces and three cross-sections for ratios 1:2:3. The cited paper provides model context.",
        paper="10.1103/pknl-24xd",
    ),
    "lorenz": source(
        "Lorenz (1963)",
        "E. N. Lorenz",
        "Deterministic Nonperiodic Flow",
        "Original simulation. Fourth-order Runge–Kutta trajectory using the published equations.",
        paper="10.1175/1520-0469(1963)020<0130:DNF>2.0.CO;2",
        research=False,
    ),
    "penguins": source(
        "Palmer LTER (2007–09)",
        "K. B. Gorman, T. D. Williams & W. R. Fraser. "
        "Data packaged by A. M. Horst, A. P. Hill & K. B. Gorman.",
        "Palmer Archipelago penguin measurements",
        "342 of 344 records with complete bill and flipper measurements, grouped by species. Palmer Station LTER and US LTER Network. Package DOI https://doi.org/10.5281/zenodo.3960218",
        data="https://allisonhorst.github.io/palmerpenguins/",
        paper="10.1371/journal.pone.0090081",
        license="CC0",
    ),
    "airfoil": source(
        "Brooks et al. (1989)",
        "T. Brooks, D. Pope & M. Marcolini",
        "Airfoil Self-Noise · UCI",
        "66 wind tunnel measurements at 0° and a chord of 0.3048 m, grouped by speed.",
        data="https://doi.org/10.24432/C5VW2C",
        license="CC BY 4.0",
    ),
    "wine": source(
        "Cortez et al. (2009)",
        "P. Cortez, A. Cerdeira, F. Almeida, T. Matos & J. Reis",
        "Wine Quality · UCI",
        "Pearson correlations for seven fields in 1,599 red wines.",
        data="https://doi.org/10.24432/C56S3T",
        paper="10.1016/j.dss.2009.05.016",
        license="CC BY 4.0",
    ),
    "ising": source(
        "Yang (1952)",
        "C. N. Yang",
        "The Spontaneous Magnetization of a Two-Dimensional Ising Model",
        "Original Metropolis simulation, six chains per size and temperature. The exact curve follows Yang.",
        paper="10.1103/PhysRev.85.808",
    ),
    "domains": source(
        "Onsager (1944)",
        "L. Onsager",
        "Crystal Statistics. I. A Two-Dimensional Model with an Order-Disorder Transition",
        "Original simulation. Spin snapshots on 64 × 64 periodic lattices after 2,400 sweeps.",
        paper="10.1103/PhysRev.65.117",
    ),
    "rheology": source(
        **PHYSICS,
        note="51 simulation runs regrouped by friction. Packing and sliding fractions from the authors’ CSV.",
    ),
    "fluctuations": source(
        **PHYSICS,
        note="Three simulated pressure and packing time series, normalized by their individual means.",
    ),
    "strain": source(
        "LIGO & Virgo (2016)",
        "LIGO Scientific Collaboration and Virgo Collaboration",
        "GW150914 · Gravitational Wave Open Science Center",
        "H1 and L1 strain from GWTC-1 v3. One-sided Welch amplitude spectra for 32 s including instrument noise. "
        "Data service by LIGO, Virgo and KAGRA. R. Abbott et al. (2021) https://doi.org/10.1016/j.softx.2021.100658. "
        "We acknowledge NSF, STFC, MPS, Lower Saxony, ARC, EGO and the partners supporting LIGO, Virgo, GEO600 and KAGRA. Full acknowledgement https://gwosc.org/acknowledgement/",
        data="https://doi.org/10.7935/82H3-HH23",
        paper="10.1103/PhysRevLett.116.061102",
        license="CC BY 4.0",
    ),
    "seismicity": source(
        "USGS ComCat (2023)",
        "U.S. Geological Survey",
        "ANSS Comprehensive Earthquake Catalog",
        "518 earthquakes of magnitude 5.5 or higher in 2023. USGS network, locations, depths and magnitudes only. U.S. public domain. Catalogue DOI https://doi.org/10.5066/F7MS3QZH",
        data="https://earthquake.usgs.gov/data/comcat/",
        license="USGS public domain",
    ),
    "cities": source(
        "World Bank WDI",
        "United Nations Population Division, World Urbanization Prospects, via World Bank WDI",
        "Urban population (% of total) · SP.URB.TOTL.IN.ZS",
        "1960–2024 for Brazil, India, Japan and Korea. National definitions vary. WDI snapshot 2026-12-16. "
        "World Bank terms https://datacatalog.worldbank.org/public-licenses "
        "Underlying UN WUP https://population.un.org/wup/ · https://creativecommons.org/licenses/by/3.0/igo/",
        data="https://data.worldbank.org/indicator/SP.URB.TOTL.IN.ZS",
        license="CC BY 4.0",
    ),
}
CREDITS["airfoil"]["paper"] = "https://ntrs.nasa.gov/citations/19890016302"
CREDITS["cities"]["additionalTerms"] = [
    ["WDI terms", "https://datacatalog.worldbank.org/public-licenses"],
    ["UN WUP terms", "https://creativecommons.org/licenses/by/3.0/igo/"],
]


def gallery_items(demos):
    return [
        dict(
            id=k, name=name, title=title, detail=detail, spatial=k in THREE_D, credit=CREDITS.get(k)
        )
        for k, (name, title, detail) in demos.items()
    ]


def citation(key):
    """Copy a plain-text citation into the function without evaluating external text."""
    if isinstance(key, str) and key.startswith("paper:"):
        from .author_cases import notice

        return notice(key[6:])
    ref = CREDITS.get(key)
    if not ref:
        return ""
    fields = [
        ref[k] for k in ("by", "authors", "title", "note", "paper", "data", "license", "terms")
    ]
    if ref["license"]:
        fields.append(
            "Plotting code and presentation by PyFigEdit. The terms above cover the named data. Keep source notices and identify further changes."
        )
    return "\n".join(filter(None, fields))


def data_credit(key):
    """Stable provenance columns shared by the original selection and its exports."""
    if isinstance(key, str) and key.startswith("paper:"):
        from .author_cases import source_row

        return source_row(key[6:])
    ref = CREDITS.get(key)
    if not ref or not ref["license"]:
        return None
    changes = " ".join(filter(None, [ref["title"], ref["note"], ref["paper"]]))
    return (ref["authors"], ref["data"], ref["terms"], changes)


def credited_source(key, text):
    """The render function keeps attribution when pasted without the module header."""
    credit = citation(key)
    if not credit:
        return text
    marker = "def make_figure("
    first = text.index("\n", text.index(marker)) + 1
    lines = [
        textwrap.fill(v, 88, break_long_words=False, break_on_hyphens=False)
        for v in credit.splitlines()
    ]
    note = textwrap.indent("\n".join(lines), "    ")
    return text[:first] + '    """Original example sources\n' + note + '\n    """\n' + text[first:]


def walkthrough_layout():
    """One undo step separates the same plain drawing from its edited version."""
    edits = {
        "ax0:title": {"text": "Magnetic field response", "size": 14, "weight": "bold"},
        "ax0:xlabel": {"text": "Magnetic field (T)"},
        "ax0:ylabel": {"text": "Normalized signal (a.u.)"},
        "gid:DNP": {
            "color": "#006b63",
            "linewidth": 2.0,
            "marker": "o",
            "markersize": 5,
            "markerfacecolor": "#ffffff",
            "markeredgecolor": "#006b63",
        },
        "gid:EPR": {
            "color": "#a24523",
            "linewidth": 1.5,
            "linestyle": "--",
            "marker": "s",
            "markersize": 3.4,
        },
    }
    return {
        "edits": edits,
        "history": {
            "undo": [{"name": "Field sweep", "label": "Restyle field sweep", "edits": {}}],
            "redo": [],
        },
    }
