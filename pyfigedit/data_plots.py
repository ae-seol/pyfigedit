"""Built-in trusted plotting templates used for previews and editable source."""

from __future__ import annotations

import base64
import inspect
import io
from textwrap import indent
from pathlib import Path

from .plot_data import GRIDS, Dataset, _cell
from .workspace import project


def _draw_traces(data, settings):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.8, 4.65), layout="none")
    fig.subplots_adjust(left=0.14, right=0.955, bottom=0.16, top=0.89)
    ax.set_gid("plot")
    for key, series in data.items():
        x, y = series["x"], series["y"]
        style = dict(gid="plot." + key, label=str(series["label"].item()))
        if "error" in series:
            errors = ax.errorbar(
                x,
                y,
                yerr=series["error"],
                fmt="o" if settings["kind"] == "scatter" else "-",
                markersize=4,
                capsize=2,
                linewidth=1.6,
                **style,
            )
            errors.lines[0].set_gid("plot." + key)
        elif settings["kind"] == "scatter":
            ax.scatter(x, y, s=24, **style)
        elif settings["kind"] == "bar":
            ax.bar(x, y, **style)
        else:
            ax.plot(x, y, linewidth=1.8, marker="o" if len(x) == 1 else None, **style)
    ax.set(title=settings["title"], xlabel=settings["xlabel"], ylabel=settings["ylabel"])
    if len(data) > 1:
        ax.legend(
            loc=settings.get("legend", "best"), frameon=False, ncols=max(1, (len(data) + 7) // 8)
        )
    return fig


def _draw_points(data, settings):
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(6.6, 5.5), layout="none")
    ax = fig.add_axes([0.09, 0.12, 0.79, 0.76], projection="3d", gid="plot")
    s = data["series01"]
    ax.scatter(s["x"], s["y"], s["z"], s=22, gid="plot.series01")
    ax.set(
        title=settings["title"],
        xlabel=settings["xlabel"],
        ylabel=settings["ylabel"],
        zlabel=settings["zlabel"],
    )
    ax.tick_params(labelsize=8, pad=1)
    return fig


def _draw_field(data, settings):
    import numpy as np
    import matplotlib.pyplot as plt

    field = data["field"]
    x, y, z = field["x"], field["y"], field["z"]
    kind, cmap = settings["kind"], settings["cmap"]
    spatial = kind in ("surface", "contour3d")
    fig = plt.figure(figsize=(7.3, 5.55), layout="none")
    if spatial:
        ax = fig.add_axes([0.055, 0.11, 0.655, 0.78], projection="3d", gid="plot")
        grid_x, grid_y = np.meshgrid(x, y)
        if kind == "surface":
            artist = ax.plot_surface(
                grid_x, grid_y, z, rcount=150, ccount=150, cmap=cmap, linewidth=0, antialiased=False
            )
        else:
            artist = ax.contour(grid_x, grid_y, z, levels=12, cmap=cmap, linewidths=1.4)
        ax.view_init(elev=28, azim=-55)
        ax.set_zlabel(settings["zlabel"], labelpad=3)
        ax.tick_params(labelsize=8, pad=1)
    else:
        ax = fig.add_axes([0.13, 0.14, 0.65, 0.73], gid="plot")
        if kind == "map":
            artist = ax.pcolormesh(x, y, z, shading="nearest", cmap=cmap)
        else:
            artist = ax.contour(x, y, z, levels=12, cmap=cmap, linewidths=1.4)
    artist.set_gid("plot.field")
    ax.set(title=settings["title"], xlabel=settings["xlabel"], ylabel=settings["ylabel"])
    bar = fig.colorbar(artist, cax=fig.add_axes([0.843, 0.21, 0.022, 0.58]))
    bar.set_label(settings["zlabel"])
    return fig


def _column_width(fig, width):
    """Set the physical print size and leave space for labels in one column."""
    if width == "double":
        fig.set_size_inches(178 / 25.4, 178 / 25.4 * fig.get_figheight() / fig.get_figwidth())
        return
    ax = fig.axes[0]
    spatial = ax.name == "3d"
    side_bar = len(fig.axes) > 1
    fig.set_size_inches(86 / 25.4, 3.05 if spatial else 2.65)
    if spatial:
        ax.set_position([0.025, 0.12, 0.65 if side_bar else 0.91, 0.79])
        ax.tick_params(labelsize=7, pad=0)
        ax.set_box_aspect(ax.get_box_aspect().copy(), zoom=0.86)
        ax.zaxis.label.set_size(8)
        ax.zaxis.labelpad = 1
        ax.xaxis.labelpad = ax.yaxis.labelpad = 1
    else:
        ax.set_position([0.19, 0.19, 0.51 if side_bar else 0.76, 0.68])
        ax.tick_params(labelsize=8, pad=2)
    ax.title.set_size(10)
    ax.xaxis.label.set_size(8)
    ax.yaxis.label.set_size(8)
    if ax.get_legend():
        for label in ax.get_legend().get_texts():
            label.set_fontsize(7.5)
    if side_bar:
        bar = fig.axes[-1]
        bar.set_position([0.802, 0.25, 0.026, 0.50])
        bar.tick_params(labelsize=7, pad=1)
        bar.yaxis.label.set_size(8)
        bar.yaxis.labelpad = 2


def _builder(kind):
    return _draw_field if kind in GRIDS else _draw_points if kind == "points3d" else _draw_traces


def drawing_project(info):
    """Only templates and string literals enter auto-run code. No input is Python."""
    from . import load_results

    if not isinstance(info, dict) or not all(isinstance(v, str) for v in info.values()):
        raise ValueError("Expected text plot settings.")
    import pprint

    template = inspect.getsource(_builder(info["kind"])).split("\n", 1)[1]
    if info.get("width") in ("single", "double"):
        head = template.rsplit("    return fig", 1)[0]
        template = (
            head
            + "\n"
            + indent(inspect.getsource(_column_width), "    ")
            + '\n    _column_width(fig,settings["width"])\n    return fig\n'
        )
    settings = {k: v for k, v in info.items() if k not in ("table", "origin", "filter")}
    literals = pprint.pformat(settings, width=82, sort_dicts=False).replace("\n", "\n    ")
    source = (
        'def make_figure(database="results.sqlite"):\n'
        '    """Redraw the selected measurements without reloading the original data file."""\n'
        + indent(inspect.getsource(load_results), "    ")
        + "\n"
        '    data = load_results(database)["plot"]\n'
        "    settings = " + literals + "\n" + template.rstrip() + "\n"
    )
    columns = "single" if info.get("width") == "single" else "double"
    return project(
        dict(
            name=Path(info["origin"]).stem[:100],
            filename="figure.py",
            entry="make_figure",
            source=source,
            paper={"columns": columns},
        )
    )


def _line_samples(values):
    """Keep endpoints, local peaks and missing-value gaps in a bounded preview."""
    import numpy as np

    n = len(values)
    if n <= 1200:
        return np.arange(n)
    y = np.ma.asarray(values, dtype=float).filled(np.nan)
    size = (n + 298) // 299
    blocks = (n + size - 1) // size
    view = np.full((blocks, size), np.nan)
    view.flat[:n] = y
    keep = np.isfinite(view)
    starts = np.arange(blocks) * size
    low = starts + np.where(keep, view, np.inf).argmin(axis=1)
    high = starts + np.where(keep, view, -np.inf).argmax(axis=1)
    gaps = starts + (~keep).argmax(axis=1)
    indices = np.unique(np.r_[0, starts, low, high, gaps, n - 1])
    return indices[indices < n]


def _small(data, settings):
    import numpy as np

    view = {}
    for key, s in data.items():
        if settings["kind"] in GRIDS:
            a, b = s["z"].shape
            ii = np.linspace(0, a - 1, min(a, 100), dtype=int)
            jj = np.linspace(0, b - 1, min(b, 100), dtype=int)
            view[key] = {"x": s["x"][jj], "y": s["y"][ii], "z": s["z"][np.ix_(ii, jj)]}
        else:
            n = len(s["x"])
            take = (
                _line_samples(s["y"])
                if settings["kind"] == "line"
                else np.linspace(
                    0, n - 1, min(n, 120 if settings["kind"] == "bar" else 1200), dtype=int
                )
            )
            view[key] = {
                k: np.asanyarray(v)[take] if np.ndim(v) == 1 else np.asanyarray(v)
                for k, v in s.items()
            }
    return view


def _values_table(data, settings, spec, dataset):
    """Show only aligned samples from the active selection, including filters."""

    def show(v):
        if getattr(v, "mask", False):
            return ""
        if isinstance(v, float):
            return f"{v:.8g}" if v == v and abs(v) != float("inf") else ""
        return _cell(v)

    if settings["kind"] in GRIDS:
        s = data["field"]
        x, y, z = s["x"], s["y"], s["z"]
        headers = ["Y / X", *(show(v) for v in x[:8])]
        return dict(
            headers=headers,
            preview=[[show(y[i]), *(show(v) for v in row[:8])] for i, row in enumerate(z[:5])],
        )
    names = dataset.names
    first = next(iter(data.values()))
    if settings.get("split"):
        name, labels, indices = dataset.groups[spec["split"]]
        x = dataset.values.get(spec.get("x"), range(len(indices)))
        cols = list(spec["ys"]) + ([spec["error"]] if spec.get("error") else [])
        return dict(
            headers=[name, names.get(spec.get("x"), "Index"), *[names[k] for k in cols]],
            preview=[
                [labels[idx], show(x[i]), *[show(dataset.values[k][i]) for k in cols]]
                for i, idx in enumerate(indices[:5])
            ],
        )
    fields = [(names.get(spec.get("x"), "Index"), first["x"])]
    fields.extend((series["label"], series["y"]) for series in data.values())
    if "error" in first:
        fields.append((names[spec["error"]], first["error"]))
    if "z" in first:
        fields.append((names[spec["z"]], first["z"]))
    if spec.get("filter"):
        fields.insert(0, (dataset.groups[spec["filter"]][0], [spec["value"]] * 5))
    return dict(
        headers=[k for k, v in fields],
        preview=[[show(v) for v in row] for row in zip(*(values[:5] for _, values in fields))],
    )


class PlotReader:
    """This object belongs to a disposable import worker, isolated from figure runtimes."""

    def __init__(self, folder, name):
        self.folder = Path(folder)
        self.dataset = Dataset(self.folder / "input" / name)
        self.info = None
        self.revision = 0

    def inspect(self, **options):
        self.info = None
        return self.dataset.inspect(**options)

    def preview(self, spec):
        from matplotlib import pyplot as plt
        from .preferences import register_fonts

        register_fonts()
        self.info = None
        data, info, caption = self.dataset.select(spec)
        view = _small(data, info)
        if any(
            view[k]["z" if info["kind"] in GRIDS else "y"].size
            < series["z" if info["kind"] in GRIDS else "y"].size
            for k, series in data.items()
        ):
            caption += " · Sampled preview"
        with plt.rc_context():
            try:
                fig = _builder(info["kind"])(view, info)
                if info.get("width"):
                    _column_width(fig, info["width"])
                out = io.BytesIO()
                fig.savefig(out, format="png", dpi=560 / fig.get_figwidth(), facecolor="white")
            finally:
                plt.close("all")
        self.info = info
        self.spec = spec
        self.revision += 1
        return dict(
            preview=self.revision,
            caption=caption,
            table=_values_table(data, info, spec, self.dataset),
            image="data:image/png;base64," + base64.b64encode(out.getvalue()).decode("ascii"),
        )

    def finish(self, preview):
        from .plot_selection import selection, source_credits, write_selection

        if self.info is None or self.revision != preview:
            raise ValueError("Plot settings changed. Check the latest preview.")
        result, info, caption = self.dataset.select(self.spec)
        path = self.folder / "results.sqlite"
        if path.exists():
            path.unlink()
        mapping = selection(self.dataset, self.spec, info, caption, result)
        credits = source_credits(self.dataset.path) if self.dataset.native else ()
        write_selection(path, result, mapping, credits)
        return {"settings": info, "caption": caption}
