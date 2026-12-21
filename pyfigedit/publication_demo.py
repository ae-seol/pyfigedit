"""Editable layout of the spectral-detail demonstration."""


def publication_layout():
    panel = "gid:spectra"
    mapping = "gid:map"
    text = dict(
        kind="note",
        x=0,
        y=0,
        size=10,
        weight="bold",
        family="DejaVu Sans",
        style="normal",
        ha="left",
        va="center",
        color="#151A24",
        zorder=15,
        visible=True,
        alpha=1,
        rotation=0,
        dy=-0.075,
    )
    edits = {
        panel: dict(xmin=1.4, xmax=1.72, yfit="window", ymargin=0.072),
        "new:label-a": dict(text, text="(a)", panel=panel, dx=-0.070),
        "new:label-b": dict(text, text="(b)", panel=mapping, dx=-0.066),
        "new:energy-band": dict(
            kind="vspan",
            panel=panel,
            start=1.481,
            end=1.524,
            facecolor="#3882C0",
            edgecolor="none",
            linewidth=0,
            linestyle="-",
            alpha=0.10,
            zorder=0.7,
            visible=True,
        ),
        "new:energy-line": dict(
            kind="vline",
            panel=panel,
            value=1.506,
            linewidth=0.75,
            linestyle=":",
            color="#5A6982",
            alpha=0.9,
            zorder=1.45,
            visible=True,
        ),
        "new:detail": dict(
            kind="inset",
            panel=panel,
            x=0.58,
            y=0.103,
            w=0.392,
            h=0.366,
            xmin=1.614,
            xmax=1.692,
            ymin=0.012,
            ymax=0.24,
            ticks=True,
            size=6.6,
            showBox=True,
            connectors=True,
            color="#3E4F68",
            facecolor="#FFFFFF",
            linewidth=0.6,
            linestyle="--",
            zorder=11,
            visible=True,
        ),
        "new:length": dict(
            kind="scalebar",
            panel=mapping,
            orientation="x",
            length=2,
            text="{length} µm",
            x=0.077,
            y=0.846,
            dx=0,
            dy=0,
            size=8,
            family="DejaVu Sans",
            weight="normal",
            linewidth=2.2,
            color="#FFFFFF",
            alpha=1,
            zorder=11,
            visible=True,
        ),
    }
    return {
        "edits": edits,
        "names": {
            "new:energy-band": "Peak window",
            "new:energy-line": "Reference",
            "new:detail": "Weak peak",
            "new:length": "Scale bar",
        },
    }


def comparison_layout():
    # One shared Normalize controls both images and the common colorbar.
    edits = {"gid:response_2": {"cfit": "symmetric"}}
    for i, letter in enumerate("ab", 1):
        parent = "gid:panel_" + str(i)
        edits["new:label-" + letter] = dict(
            kind="note",
            panel=parent,
            text="(" + letter + ")",
            x=0,
            y=0,
            dx=-0.073 if i == 1 else -0.047,
            dy=-0.055,
            size=10,
            weight="bold",
            color="#151A24",
            family="DejaVu Sans",
            style="normal",
            ha="left",
            va="center",
            alpha=1,
            rotation=0,
            zorder=15,
            visible=True,
        )
        edits["new:time-" + letter] = dict(
            kind="vline",
            panel=parent,
            value=0,
            color="#465366",
            alpha=0.70,
            linewidth=0.65,
            linestyle="--",
            zorder=3,
            visible=True,
        )
    return {"edits": edits, "names": {"gid:response_1": "Signal A", "gid:response_2": "Signal B"}}
