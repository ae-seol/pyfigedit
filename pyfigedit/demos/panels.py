"""Two panels from one read-only SQLite file. Switch runs in Arguments."""

from pyfigedit import load_results


def make_figure(database="results.sqlite", run="baseline"):
    """Choose baseline or treated to plot the other run with the same layout."""
    import matplotlib.pyplot as plt

    # A panel owns its columns and units. Values remain ordered by sample time.
    panels = {"voltage": (r"$V(t)$ (mV)", "#2961B4"), "current": (r"$I(t)$ (µA)", "#BD5A32")}
    results = load_results(database)
    data = {key: results[key][run] for key in panels}
    print(
        f"SQLite · {run} · " + ", ".join(f"{key} = {len(d['x'])} rows" for key, d in data.items())
    )

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.2), layout="none", sharex=True)
    fig.subplots_adjust(left=0.105, bottom=0.19, right=0.97, top=0.84, wspace=0.34)
    for letter, ax, (key, (unit, color)) in zip("ab", axes, panels.items()):
        panel = data[key]
        time, y, sigma = panel["x"], panel["y"], panel["sigma"]
        ax.set_gid(key)
        ax.plot(time, y, color=color, lw=1.5, label=run.title(), gid=f"{key}_trace")
        ax.fill_between(
            time,
            y - sigma,
            y + sigma,
            alpha=0.18,
            lw=0,
            color=color,
            label=r"$\pm 1\sigma$",
            gid=f"{key}_uncertainty",
        )
        ax.set(xlabel="Time (s)", ylabel=unit, xlim=(0, 12))
        ax.set_title(f"({letter})  {key.title()}", loc="left", fontsize=11, weight="bold", pad=10)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(frameon=False, fontsize=8, loc="lower right")
    return fig
