"""GW150914 v3. Detector strain amplitude spectral density, including instrument noise.

32 seconds from GPS 1126259447, Hann 4 s, 50% overlap. This is not an isolated merger waveform.
LIGO Scientific Collaboration and Virgo Collaboration. https://doi.org/10.7935/82H3-HH23
CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
"""

import matplotlib.pyplot as plt

from pyfigedit import load_results


def make_figure(database="results.sqlite"):
    detectors = load_results(database)["asd"]
    fig, ax = plt.subplots(figsize=(7.4, 4.7), layout="none")
    fig.subplots_adjust(left=0.135, right=0.96, top=0.78, bottom=0.205)
    ax.set_gid("asd")
    for key, label, color in (("H1", "Hanford", "#b94932"), ("L1", "Livingston", "#135aaa")):
        spectrum = detectors[key]
        ax.loglog(
            spectrum["x"],
            spectrum["y"],
            lw=0.8,
            label=label,
            color=color,
            alpha=0.86,
            gid="asd." + key,
        )
    ax.set(xlim=(20, 800), xlabel="Frequency (Hz)", ylabel=r"Strain ASD  (Hz$^{-1/2}$)")
    ticks = [20, 40, 80, 160, 320, 640]
    ax.set_xticks(ticks, [str(t) for t in ticks])
    ax.tick_params(axis="x", which="minor", labelbottom=False)
    ax.grid(which="major", color="#dce3ec", lw=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.text(0.055, 0.914, "LIGO detector spectra", fontsize=14, weight="bold", color="#183554")
    fig.text(
        0.055,
        0.85,
        "GW150914    /    32 s of strain including detector noise    /    4 s Hann windows",
        fontsize=8.7,
        color="#47617d",
    )
    fig.text(
        0.055,
        0.017,
        "LIGO & Virgo via GWOSC  ·  Welch spectra  ·  doi.org/10.7935/82H3-HH23\n"
        "gwosc.org/acknowledgement/  ·  CC BY 4.0  ·  https://creativecommons.org/licenses/by/4.0/",
        size=7,
        va="bottom",
        color="#516680",
    )
    fig._pyfigedit_gallery_key = "strain"
    return fig
