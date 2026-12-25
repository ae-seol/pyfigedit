"""Describe, edit, and export Matplotlib figures without modifying plotted data.

IDs prefer a unique artist gid; structural IDs remain independent of labels and
data values.  Geometry uses fractions of the complete figure, with y downward.
"""

from __future__ import annotations

import ast
import inspect
import math
import re
import textwrap
from collections import Counter
from functools import lru_cache
from urllib.parse import quote, unquote

import numpy as np
from matplotlib import colors as mcolors
from matplotlib.collections import Collection, LineCollection, PathCollection, QuadMesh
from matplotlib.contour import ContourSet
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.text import Annotation, Text
from matplotlib.ticker import (
    FixedFormatter,
    FixedLocator,
    MultipleLocator,
    NullLocator,
    StrMethodFormatter,
)
from matplotlib.transforms import Bbox, IdentityTransform

from . import artist_runtime as rt
from . import color_scale, insets, range_math, spatial_clip
from .artist_codegen import overlay_source, prune_source
from .presentation import clean_edits, source_dpi

_PROPS = {
    "figure": {"width", "height", "facecolor"},
    "axes": {
        "x",
        "y",
        "w",
        "h",
        "xmin",
        "xmax",
        "ymin",
        "ymax",
        "xscale",
        "yscale",
        "aspect",
        "facecolor",
        "gridX",
        "gridY",
        "gridcolor",
        "gridalpha",
        "gridwidth",
        "gridstyle",
        "spines",
        "spinecolor",
        "spinewidth",
        "visible",
        "zorder",
        "xfit",
        "yfit",
        "xmargin",
        "ymargin",
    },
    "ticks": {
        "size",
        "color",
        "family",
        "weight",
        "rotation",
        "pad",
        "length",
        "width",
        "direction",
        "side",
        "step",
        "values",
        "labels",
        "format",
        "minor",
        "dx",
        "dy",
    },
    "text": {
        "text",
        "size",
        "color",
        "family",
        "weight",
        "style",
        "rotation",
        "ha",
        "va",
        "alpha",
        "visible",
        "dx",
        "dy",
    },
    "line": {
        "dx",
        "dy",
        "label",
        "color",
        "linewidth",
        "linestyle",
        "marker",
        "markersize",
        "markevery",
        "markerfacecolor",
        "markeredgecolor",
        "markeredgewidth",
        "alpha",
        "visible",
        "zorder",
    },
    "scatter": {
        "label",
        "color",
        "edgecolor",
        "size",
        "alpha",
        "visible",
        "zorder",
        "cmap",
        "vmin",
        "vmax",
    },
    "image": {"cmap", "vmin", "vmax", "alpha", "visible", "zorder", "interpolation"},
    "patch": {
        "label",
        "facecolor",
        "edgecolor",
        "linewidth",
        "linestyle",
        "alpha",
        "hatch",
        "visible",
        "zorder",
    },
    "bar": {
        "label",
        "facecolor",
        "edgecolor",
        "linewidth",
        "linestyle",
        "alpha",
        "hatch",
        "visible",
        "zorder",
    },
    "legend": {
        "dx",
        "dy",
        "size",
        "family",
        "color",
        "weight",
        "ncols",
        "title",
        "titlesize",
        "titlefamily",
        "entryfamilies",
        "style",
        "frame",
        "facecolor",
        "edgecolor",
        "framealpha",
        "loc",
        "labels",
        "visible",
        "zorder",
    },
    "colorbar": {
        "x",
        "y",
        "w",
        "h",
        "cmap",
        "vmin",
        "vmax",
        "label",
        "labelsize",
        "family",
        "tickfamily",
        "ticksize",
        "tickcolor",
        "tickpad",
        "step",
        "visible",
    },
    "new": {
        "kind",
        "sourceTab",
        "ratio",
        "panelName",
        "panel",
        "edgecolor",
        "value",
        "start",
        "end",
        "dataX",
        "dataY",
        "arrow",
        "length",
        "orientation",
        "showLabel",
        "sampleSource",
        "followSample",
        "autoText",
        "xmin",
        "xmax",
        "ymin",
        "ymax",
        "showBox",
        "connectors",
        "ticks",
        "xside",
        "yside",
        "xreverse",
        "yreverse",
        "x",
        "y",
        "dx",
        "dy",
        "w",
        "h",
        "text",
        "size",
        "family",
        "weight",
        "style",
        "rotation",
        "ha",
        "va",
        "color",
        "linewidth",
        "linestyle",
        "facecolor",
        "alpha",
        "visible",
        "zorder",
    },
}

_CAMERA = {
    "box3D",
    "grid3D",
    "surface",
    "azimuth",
    "elevation",
    "roll",
    "projection",
    "zAspect",
    "meshSize",
    "zLabel",
}
_SPATIAL_LIMITS = {"zmin", "zmax", "zfit", "zmargin", "zscale"}
_COORDINATE_LIMITS = {dim + key for dim in "xyz" for key in ("min", "max", "fit")}
_PROPS["axes"].update(_CAMERA | _SPATIAL_LIMITS | {"grid3D", "box3D"})
_PROPS["axes"].update({"xlinthresh", "ylinthresh", "zlinthresh"})
_PROPS["new"].update(_PROPS["legend"] | {"legendSource", "entryIndex"})
_PROPS["new"].update({"arrowStyle", "headSize", "curvature"})
_PROPS["patch"].update({"vectorLength", "headRatio", "pivot", "normalize"})
_PROPS["scatter"].update({"marker", "linewidth"})
_PROPS["patch"].add("errorStyle")
_PROPS["patch"].update({"surfaceMode", "meshColor", "meshWidth", "meshStyle", "depthSort", "levelDensity"})
_PROPS["patch"].add("cmap")
_COLOR_SCALE_PROPS = {"vmin", "vmax", "normMode", "vcenter", "linthresh", "cfit", "cgroup"}
for _scalar_kind in ("scatter", "image", "colorbar", "patch"):
    _PROPS[_scalar_kind].update(_COLOR_SCALE_PROPS)
_RASTER_KINDS = {"line", "scatter", "image", "patch", "bar"}
for _series_kind in _RASTER_KINDS:
    _PROPS[_series_kind].add("rasterized")

_BOOL = {
    "normalize",
    "box3D",
    "grid3D",
    "surface",
    "visible",
    "rasterized",
    "gridX",
    "gridY",
    "minor",
    "frame",
    "arrow",
    "showBox",
    "showLabel",
    "connectors",
    "ticks",
    "xreverse",
    "yreverse",
    "followSample",
    "autoText",
}
_STR = {
    "surfaceMode", "meshColor", "meshStyle", "depthSort", "levelDensity",
    "errorStyle",
    "arrowStyle",
    "pivot",
    "legendSource",
    "projection",
    "zLabel",
    "kind",
    "sourceTab",
    "panelName",
    "panel",
    "facecolor",
    "color",
    "edgecolor",
    "gridcolor",
    "gridstyle",
    "spines",
    "spinecolor",
    "xscale",
    "yscale",
    "zscale",
    "family",
    "tickfamily",
    "titlefamily",
    "entryfamilies",
    "mathfamily",
    "style",
    "ha",
    "va",
    "label",
    "text",
    "linestyle",
    "marker",
    "markerfacecolor",
    "markeredgecolor",
    "cmap",
    "interpolation",
    "hatch",
    "direction",
    "side",
    "values",
    "labels",
    "format",
    "title",
    "loc",
    "tickcolor",
    "normMode",
    "cfit",
    "cgroup",
    "orientation",
    "xfit",
    "yfit",
    "zfit",
    "xside",
    "yside",
    "sampleSource",
}

_POLYMORPHIC = {"weight", "aspect"}


def _authored_objects(fig):
    """Find editor overlays without materializing every native 2D and 3D tick."""
    from matplotlib.axes import Axes
    from matplotlib.figure import SubFigure

    for child in fig.get_children():
        if isinstance(child, (Axes, SubFigure)):
            yield from _authored_objects(child)
        if hasattr(child, "_pfe_new_props"):
            yield child


def _records(fig):
    """Yield structural ID, kind, artist, parent structural ID, name."""
    yield "fig", "figure", fig, None, "Figure"
    for index, line in enumerate(rt._figure_lines(fig)):
        yield f"fig:line{index}", "line", line, "fig", _name(line, f"Line {index + 1}")
    for index, text in enumerate(x for x in fig.texts if rt._native(x)):
        yield (
            f"fig:text{index}",
            "annotation" if isinstance(text, Annotation) else "text",
            text,
            "fig",
            text.get_text() or f"Text {index + 1}",
        )
    for index, legend in enumerate(rt._legends(fig)):
        yield f"fig:legend{index}", "legend", legend, "fig", "Figure legend"
    axes = rt._axes(fig)
    axis_ids = {id(ax): f"ax{index}" for index, ax in enumerate(axes)}
    for ai, ax in enumerate(axes):
        aid = f"ax{ai}"
        parent = axis_ids.get(id(ax.axes), "fig") if ax.axes is not ax else "fig"
        yield aid, "axes", ax, parent, ax.get_label() or f"Axes {ai + 1}"
        for child, kind, obj in (
            ("title", "title", ax.title),
            ("xlabel", "xlabel", ax.xaxis.label),
            ("ylabel", "ylabel", ax.yaxis.label),
            ("xticks", "ticks", ax.xaxis),
            ("yticks", "ticks", ax.yaxis),
        ):
            yield (
                f"{aid}:{child}",
                kind,
                obj,
                aid,
                {
                    "title": "Title",
                    "xlabel": "X label",
                    "ylabel": "Y label",
                    "xticks": "X ticks",
                    "yticks": "Y ticks",
                }[child],
            )
        if ax.name == "3d":
            yield f"{aid}:zlabel", "zlabel", ax.zaxis.label, aid, "Z label"
            yield f"{aid}:zticks", "ticks", ax.zaxis, aid, "Z ticks"
        for child, obj in (("lefttitle", ax._left_title), ("righttitle", ax._right_title)):
            if obj.get_text():
                yield (
                    f"{aid}:{child}",
                    "title",
                    obj,
                    aid,
                    "Left title" if child == "lefttitle" else "Right title",
                )
        for index, line in enumerate(x for x in ax.lines if rt._native(x)):
            yield f"{aid}:line{index}", "line", line, aid, _name(line, f"Line {index + 1}")
        for index, scatter in enumerate(
            x for x in ax.collections if isinstance(x, PathCollection) and rt._native(x)
        ):
            yield (
                f"{aid}:scatter{index}",
                "scatter",
                scatter,
                aid,
                _name(scatter, f"Scatter {index + 1}"),
            )
        for index, image in enumerate(x for x in ax.images if rt._native(x)):
            yield f"{aid}:image{index}", "image", image, aid, _name(image, f"Image {index + 1}")
        for index, image in enumerate(
            x for x in ax.collections if isinstance(x, QuadMesh) and rt._native(x)
        ):
            yield f"{aid}:mesh{index}", "image", image, aid, _name(image, f"Heatmap {index + 1}")
        bars = [x for x in ax.containers if isinstance(x, BarContainer) and rt._native(x)]
        grouped = {id(patch) for bar in bars for patch in bar.patches}
        for index, bar in enumerate(bars):
            yield f"{aid}:bar{index}", "bar", bar, aid, _name(bar, f"Bars {index + 1}")
        for index, patch in enumerate(
            x for x in ax.patches if id(x) not in grouped and rt._native(x)
        ):
            yield f"{aid}:patch{index}", "patch", patch, aid, _name(patch, f"Patch {index + 1}")
        for index, patch in enumerate(
            x
            for x in ax.collections
            if not isinstance(x, (PathCollection, QuadMesh)) and rt._native(x)
        ):
            label = f"Fill {index + 1}"
            if isinstance(patch, ContourSet):
                label = ("Filled contours" if patch.filled else "Contours") + f" {index + 1}"
            yield f"{aid}:collection{index}", "patch", patch, aid, _name(patch, label)
        for index, text in enumerate(x for x in ax.texts if rt._native(x)):
            yield (
                f"{aid}:text{index}",
                "annotation" if isinstance(text, Annotation) else "text",
                text,
                aid,
                text.get_text() or f"Text {index + 1}",
            )
        for index, legend in enumerate(rt._legends(ax)):
            name = "Legend" if not index else f"Legend {index + 1}"
            yield f"{aid}:legend{index}", "legend", legend, aid, name
    for index, ax in enumerate(x for x in fig.axes if hasattr(x, "_colorbar")):
        yield f"cb{index}", "colorbar", ax._colorbar, "fig", f"Colorbar {index + 1}"
        axis = rt._colorbar_axis(ax._colorbar)
        yield (
            f"cb{index}:barlabel",
            axis.axis_name + "label",
            axis.label,
            f"cb{index}",
            "Colorbar label",
        )
        yield f"cb{index}:barticks", "ticks", axis, f"cb{index}", "Colorbar ticks"
    for obj in _authored_objects(fig):
        p = getattr(obj, "_pfe_new_props", {})
        yield (
            obj.get_gid(),
            p.get("kind", "note"),
            obj,
            p.get("panel", "fig"),
            p.get("panelName") or p.get("text") or p.get("kind", "Element").title(),
        )


def _name(obj, fallback):
    label = str(obj.get_label())
    return label if label and not label.startswith("_") else fallback


def _error_parts(fig):
    """Keep Matplotlib's editable pieces while exposing their shared series."""
    parts = {}
    for i, ax in enumerate(rt._axes(fig)):
        errors = (c for c in ax.containers if isinstance(c, ErrorbarContainer))
        for j, error in enumerate(errors):
            line, caps, stems = error.lines
            name = _name(error, f"Error bars {j + 1}")
            owner = f"{i}.{j}"
            if line is not None:
                parts[id(line)] = (name, "Measurements", owner, _name(error, ""))
            for k, cap in enumerate(caps):
                axis = "X" if error.has_xerr and (k < 2 or not error.has_yerr) else "Y"
                side = ("Lower" if k % 2 == 0 else "Upper") if len(caps) in (2, 4) else str(k + 1)
                parts[id(cap)] = (f"{side} {axis} cap · {name}", "Error cap", owner, "")
            for k, stem in enumerate(stems):
                axis = "X" if error.has_xerr and k == 0 else "Y"
                parts[id(stem)] = (f"{axis} error bars · {name}", "Error bars", owner, "")
    return parts


def _index_records(fig):
    records = list(_records(fig))
    gids = Counter(
        str(
            getattr(
                obj.ax if kind == "colorbar" else obj,
                "get_gid",
                lambda: getattr(obj, "_pyfigedit_gid", None),
            )()
            or ""
        )
        for _, kind, obj, _, _ in records
    )
    aliases = {}
    for key, kind, obj, _, _ in records:
        gid = getattr(
            obj.ax if kind == "colorbar" else obj,
            "get_gid",
            lambda: getattr(obj, "_pyfigedit_gid", None),
        )()
        aliases[key] = (
            (str(gid) if hasattr(obj, "_pfe_new_props") else "gid:" + quote(str(gid), safe=""))
            if gid and gids[str(gid)] == 1 and key != "fig"
            else key
        )
    for key, _, _, parent, _ in records:
        if (
            aliases[key] == key
            and parent
            and aliases.get(parent, "").startswith("gid:")
            and key.startswith(parent + ":")
        ):
            aliases[key] = aliases[parent] + "/" + key[len(parent) + 1 :]
    return [
        (aliases[key], kind, obj, aliases.get(parent, parent), name)
        for key, kind, obj, parent, name in records
    ]


def artist_map(fig):
    """Return stable ID to object: Artists, Colorbar, BarContainer, or X/YAxis.

    This mapping is valid for the current figure only.  It never stores arrays,
    and rebuilding it does not draw the figure or change artists.
    """
    return {key: obj for key, _, obj, _, _ in _index_records(fig)}


@lru_cache(maxsize=256)
def _hex(rgba):
    return "none" if rgba[3] == 0 else mcolors.to_hex(rgba, keep_alpha=rgba[3] < 1)


def _color(value):
    if value is None:
        return "none"
    try:
        # Resolve cycle colors in the current rc context before caching.
        return _hex(mcolors.to_rgba(value))
    except (ValueError, TypeError):
        return None


def _scalar(values):
    values = np.asarray(values)
    if not values.size:
        return None
    return float(values.flat[0]) if np.all(values == values.flat[0]) else None


def _alpha(obj):
    value = obj.get_alpha()
    return _scalar(value) if isinstance(value, (list, tuple, np.ndarray)) else value


def _array_color(values):
    values = np.asarray(values)
    if not values.size:
        return "none"
    if values.ndim == 1:
        return _color(values)
    return _color(values[0]) if np.all(values == values[0]) else None


def _box(fig, box):
    width, height = float(fig.bbox.width), float(fig.bbox.height)
    values = [box.x0 / width, 1 - box.y1 / height, box.width / width, box.height / height]
    return [float(v) if np.isfinite(v) else 0.0 for v in values]


def _scatter_points(obj):
    return np.ma.asarray(obj.get_offset_transform().transform(obj.get_offsets())).filled(np.nan)


def _tick_bounds(axis, renderer):
    # Locators often return extra labels one step beyond either limit. Match
    # the ones actually drawn, and keep the individual boxes for layout checks.
    if not axis.get_visible() or not getattr(axis.axes, "_axis3don", axis.axes.axison):
        return []
    boxes = []
    if axis.axes.name == "3d":
        # Axis3D.draw has already projected these labels. _update_ticks
        # would replace one projected coordinate with an unprojected data
        # value, yielding bogus screen boxes far outside the canvas.
        low, high = sorted(axis.get_view_interval())
        tolerance = (high - low) * 1e-10
        ticks = (
            tick
            for tick in [*axis.get_major_ticks(), *axis.get_minor_ticks()]
            if low - tolerance <= tick.get_loc() <= high + tolerance
        )
    else:
        ticks = axis._update_ticks()
    for tick in ticks:
        if not tick.get_visible():
            continue
        for text in (tick.label1, tick.label2):
            if text.get_visible() and text.get_text() and text.get_alpha() != 0:
                boxes.append(text.get_window_extent(renderer))
    return boxes


def _extent(fig, obj, renderer, points=None, tick_boxes=None):
    try:
        if isinstance(obj, rt.Line2D) and obj.axes is None:
            box = obj.get_window_extent(renderer)
            stroke = (obj.get_markeredgewidth() if obj.get_linestyle() in ("None", "none", "", " ")
                      else obj.get_linewidth())
            return box.padded(max(0.5, renderer.points_to_pixels(stroke) / 2))
        if isinstance(obj, BarContainer):
            boxes = [x.get_window_extent(renderer) for x in obj.patches if x.get_visible()]
            return Bbox.union(boxes) if boxes else Bbox.from_bounds(0, 0, 0, 0)
        if isinstance(obj, Collection):
            if getattr(obj.axes, "name", None) == "3d" and not isinstance(obj, PathCollection):
                # After projection the paths are already in the panel's 2D
                # coordinates. get_datalim can describe the entire 3D box.
                paths = [p.vertices for p in obj.get_paths() if len(p.vertices)]
                if paths:
                    vertices = np.concatenate(paths)
                    finite = vertices[np.isfinite(vertices).all(axis=1)]
                    if len(finite):
                        bounds = Bbox([finite.min(axis=0), finite.max(axis=0)])
                        return bounds.transformed(obj.get_transform())
            if isinstance(obj, PathCollection):
                points = _scatter_points(obj) if points is None else points
                points = points[np.all(np.isfinite(points), axis=1)]
                if not len(points):
                    return Bbox.from_bounds(0, 0, 0, 0)
                size = float(np.max(obj.get_sizes())) if len(obj.get_sizes()) else 1
                # Mixed-marker helpers frequently repeat the same Path once
                # per point. Measure each identity once, without changing paths.
                paths = list({id(path): path for path in obj.get_paths()}.values())
                marker = (
                    Bbox.union([path.get_extents() for path in paths])
                    if paths
                    else Bbox.from_bounds(-0.5, -0.5, 1, 1)
                )
                scale = math.sqrt(size) * fig.dpi / 72
                edge = (
                    float(np.max(obj.get_linewidths())) * fig.dpi / 144
                    if len(obj.get_linewidths())
                    else 0
                )
                return Bbox.from_extents(
                    np.min(points[:, 0]) + marker.x0 * scale - edge,
                    np.min(points[:, 1]) + marker.y0 * scale - edge,
                    np.max(points[:, 0]) + marker.x1 * scale + edge,
                    np.max(points[:, 1]) + marker.y1 * scale + edge,
                )
            if (
                type(obj) is LineCollection
                and obj.get_transform() is obj.axes.transData
                and obj.axes.transData.is_affine
                and not len(obj.get_transforms())
                and obj._offsets is None
                and isinstance(obj.get_offset_transform(), IdentityTransform)
            ):
                from .segments import segment_array

                segments = segment_array(obj)
                if segments is not None and np.isfinite(segments).all():
                    box = Bbox.null()
                    box.update_from_data_xy(segments.reshape(-1, 2))
                    return box.transformed(obj.axes.transData)
            box = obj.get_datalim(obj.axes.transData)
            return box.transformed(obj.axes.transData)
        if isinstance(obj, Annotation):
            return Text.get_window_extent(obj, renderer)
        if isinstance(obj, rt.Axis):
            boxes = _tick_bounds(obj, renderer)
            if tick_boxes is not None:
                tick_boxes.extend(_box(fig, box) for box in boxes)
            return Bbox.union(boxes) if boxes else Bbox.from_bounds(0, 0, 0, 0)
        return obj.get_window_extent(renderer)
    except (ValueError, TypeError, AttributeError):
        return Bbox.from_bounds(0, 0, 0, 0)


def _text_props(obj):
    dx, dy = getattr(obj, "_pfe_offset", (0, 0))
    return {
        "text": obj.get_text(),
        "size": float(obj.get_fontsize()),
        "color": _color(obj.get_color()),
        "family": ", ".join(obj.get_fontfamily()),
        "mathfamily": obj.get_math_fontfamily(),
        "weight": obj.get_fontweight(),
        "style": obj.get_fontstyle(),
        "rotation": float(obj.get_rotation()),
        "ha": obj.get_ha(),
        "va": obj.get_va(),
        "alpha": _alpha(obj),
        "visible": bool(obj.get_visible()),
        "dx": dx,
        "dy": dy,
    }


def _tick_props(obj):
    ticks = obj.get_major_ticks()
    tick = ticks[0] if ticks else obj._get_tick(major=True)
    text = tick.label1 if tick.label1.get_visible() else tick.label2
    low, high = ("bottom", "top") if obj.axis_name == "x" else ("left", "right")
    a, b = tick.tick1line.get_visible(), tick.tick2line.get_visible()
    side = "both" if a and b else low if a else high if b else "none"
    locator, formatter = obj.get_major_locator(), obj.get_major_formatter()
    values = (
        ", ".join(f"{float(x):g}" for x in locator.locs)
        if isinstance(locator, FixedLocator)
        else ""
    )
    result = {
        "axis": obj.axis_name,
        "size": float(text.get_fontsize()),
        "color": _color(text.get_color()),
        "family": ", ".join(text.get_fontfamily()),
        "mathfamily": text.get_math_fontfamily(),
        "weight": text.get_fontweight(),
        "rotation": float(text.get_rotation()),
        "pad": float(tick.get_pad()),
        "length": float(tick.tick1line.get_markersize()),
        "width": float(tick.tick1line.get_markeredgewidth()),
        "direction": tick._tickdir,
        "side": side,
        "step": float(locator._edge.step) if isinstance(locator, MultipleLocator) else 0,
        "values": values,
        "format": formatter.fmt if isinstance(formatter, StrMethodFormatter) else "",
        "minor": not isinstance(obj.get_minor_locator(), NullLocator),
    }
    if isinstance(formatter, FixedFormatter):
        result["labels"] = "\n".join(str(x) for x in formatter.seq)
    elif hasattr(obj, "_pfe_labels"):
        result["labels"] = obj._pfe_labels
    else:
        result["labels"] = "\n".join(text.get_text() for text in obj.get_ticklabels())
    return result


def _scatter_marker(obj):
    from matplotlib.markers import MarkerStyle

    paths = obj.get_paths()
    if len(paths) != 1:
        return "Custom"
    path = paths[0]
    for name in ("o", "s", "^", "v", "<", ">", "D", "d", "+", "x", "*", ".", "p", "h", "|", "_"):
        marker = MarkerStyle(name)
        glyph = marker.get_path().transformed(marker.get_transform())
        if (glyph.vertices.shape == path.vertices.shape and np.array_equal(glyph.codes, path.codes)
                and np.allclose(glyph.vertices, path.vertices, atol=1e-10, rtol=0)):
            return name
    return "Custom"


def _patch_props(obj):
    collection = isinstance(obj, Collection)
    linestyle = obj.get_linestyle()
    if collection:
        from matplotlib.lines import _get_dash_pattern

        patterns = getattr(obj, "_us_linestyles", ())

        # Collections return dash lengths after multiplication by line width.
        # Compare the authored pattern to the active Matplotlib defaults.
        def matches(pattern, style):
            offset, dashes = _get_dash_pattern(style)
            if dashes is None or pattern[1] is None:
                return dashes is None and pattern[1] is None
            return (
                len(dashes) == len(pattern[1])
                and np.isclose(offset, pattern[0])
                and np.allclose(dashes, pattern[1])
            )

        linestyle = next(
            (
                style
                for style in ("-", "--", "-.", ":")
                if len(patterns) and all(matches(item, style) for item in patterns)
            ),
            "Custom",
        )
    if getattr(obj, "_pfe_no_stroke", False) or linestyle in ("None", "none"):
        linestyle = "none"
    return {
        "label": str(obj.get_label()),
        "facecolor": _array_color(obj.get_facecolor())
        if collection
        else _color(obj.get_facecolor()),
        "edgecolor": _array_color(obj.get_edgecolor())
        if collection
        else _color(obj.get_edgecolor()),
        "linewidth": _scalar(obj.get_linewidth()) if collection else float(obj.get_linewidth()),
        "linestyle": linestyle,
        "alpha": _alpha(obj),
        "hatch": obj.get_hatch() or "",
        "visible": bool(obj.get_visible()),
        "zorder": float(obj.get_zorder()),
    }


def visible_spines(ax):
    return "".join(
        letter
        for name, letter in (("left", "l"), ("right", "r"), ("top", "t"), ("bottom", "b"))
        if name in ax.spines and ax.spines[name].get_visible()
    )


def _props(fig, kind, obj):
    if kind == "figure":
        w, h = fig.get_size_inches() * 25.4
        return {
            "width": float(w),
            "height": float(h),
            "facecolor": _color(fig.get_facecolor()),
            "dpi": source_dpi(fig.dpi),
        }
    if kind == "axes":
        box = obj.get_position()
        visible = visible_spines(obj)
        spine = next(iter(obj.spines.values()), None)
        xgrid, ygrid = obj.get_xgridlines(), obj.get_ygridlines()
        grid = next(
            (x for x in xgrid + ygrid if x.get_visible()),
            (xgrid + ygrid)[0] if xgrid + ygrid else None,
        )
        p = {
            "x": float(box.x0),
            "y": float(1 - box.y1),
            "w": float(box.width),
            "h": float(box.height),
            "xmin": float(obj.get_xlim()[0]),
            "xmax": float(obj.get_xlim()[1]),
            "ymin": float(obj.get_ylim()[0]),
            "ymax": float(obj.get_ylim()[1]),
            "xscale": obj.get_xscale(),
            "yscale": obj.get_yscale(),
            "aspect": obj.get_aspect(),
            "facecolor": _color(obj.get_facecolor()),
            "gridX": any(x.get_visible() for x in xgrid),
            "gridY": any(x.get_visible() for x in ygrid),
            "spines": visible,
        }
        if spine is not None:
            p.update(
                spinecolor=_color(spine.get_edgecolor()), spinewidth=float(spine.get_linewidth())
            )
        p.update(visible=bool(obj.get_visible()), zorder=float(obj.get_zorder()))
        view = getattr(obj, "_pfe_surface_axes", obj)
        source = rt._height_source(obj)
        if view.name == "3d" or source is not None:
            p.update(
                surface=view is not obj,
                native3D=obj.name == "3d",
                canSurface=source is not None,
                brightness=source is not None and source.get_array().ndim == 3,
                visible=bool(getattr(obj, "_pfe_source_visible", obj.get_visible())),
                azimuth=float(getattr(view, "azim", -55)),
                elevation=float(getattr(view, "elev", 30)),
                roll=float(getattr(view, "roll", 0)),
                projection="ortho" if np.isinf(getattr(view, "_focal_length", 1)) else "persp",
                zLabel=view.get_zlabel() if view.name == "3d" else "",
                meshSize=64,
                zAspect=0.7,
            )
            if view.name == "3d":
                for name in "xyz":
                    start, end = getattr(view, "get_" + name + "lim")()
                    p[name + "min"], p[name + "max"] = float(start), float(end)
                    p[name + "scale"] = getattr(view, "get_" + name + "scale")()
                if view is not obj or not hasattr(view, "_get_scaled_limits"):
                    for dim in "xyz":
                        p.pop(dim + "scale", None)
                p["grid3D"] = bool(getattr(view, "_draw_grid", True))
                p["box3D"] = bool(view._axis3don)
                spec = view.xaxis._axinfo["grid"]
                p.update(
                    gridcolor=_color(spec["color"]),
                    gridalpha=mcolors.to_rgba(spec["color"])[3],
                    gridwidth=float(spec["linewidth"]),
                    gridstyle="none" if spec["linestyle"] == "None" else spec["linestyle"],
                )
                for name in ("gridX", "gridY", "spines", "spinewidth", "spinecolor", "aspect"):
                    p.pop(name, None)
                p["verticalAxis"] = int(getattr(view, "_vertical_axis", 2))
                aspect = view._roll_to_vertical(view.get_box_aspect())
                p["zAspect"] = float(aspect[2] / aspect[0])
            p.update(getattr(obj, "_pfe_camera_settings", {}))
        if grid is not None and view.name != "3d":
            p.update(
                gridcolor=_color(grid.get_color()),
                gridalpha=grid.get_alpha(),
                gridwidth=float(grid.get_linewidth()),
                gridstyle="none" if grid.get_linestyle() == "None" else grid.get_linestyle(),
            )
        return p
    if kind == "ticks":
        p = _tick_props(obj)
        if obj.axes.name == "3d":
            p.pop("side", None)
            return p
        dx, dy = getattr(obj, "_pfe_offset", (0.0, 0.0))
        if obj.axis_name == "x":
            p["dy"] = dy
        else:
            p["dx"] = dx
        return p
    if kind in ("text", "annotation", "title", "xlabel", "ylabel", "zlabel"):
        return _text_props(obj)
    if kind == "line":
        linestyle, marker = obj.get_linestyle(), obj.get_marker()
        p = {
            "label": obj.get_label(),
            "color": _color(obj.get_color()),
            "linewidth": float(obj.get_linewidth()),
            "linestyle": "none" if linestyle in (None, "None", "none", "", " ") else linestyle,
            "markersize": float(obj.get_markersize()),
            "markerfacecolor": _color(obj.get_markerfacecolor()),
            "markeredgecolor": _color(obj.get_markeredgecolor()),
            "markeredgewidth": float(obj.get_markeredgewidth()),
            "alpha": _alpha(obj),
            "visible": bool(obj.get_visible()),
            "zorder": float(obj.get_zorder()),
        }
        if obj.axes is None:
            p["dx"], p["dy"] = getattr(obj, "_pfe_offset", (0.0, 0.0))
        if isinstance(marker, str) or marker is None:
            p["marker"] = "none" if marker in (None, "None", "none", "", " ") else marker
        every = obj.get_markevery()
        if every is None or isinstance(every, (int, np.integer)) and every > 0:
            p["markevery"] = int(every or 1)
        return p
    if kind in ("scatter", "image"):
        p = {
            "alpha": _alpha(obj),
            "visible": bool(obj.get_visible()),
            "zorder": float(obj.get_zorder()),
        }
        if kind == "scatter":
            p.update(
                label=obj.get_label(),
                marker=_scatter_marker(obj),
                linewidth=_scalar(obj.get_linewidths()),
                size=_scalar(obj.get_sizes()),
                edgecolor=_array_color(obj.get_edgecolors()),
            )
            if obj.get_array() is None:
                p["color"] = _array_color(obj.get_facecolors())
        if kind == "image" or obj.get_array() is not None:
            lo, hi = obj.get_clim()
            p.update(
                cmap=obj.get_cmap().name,
                vmin=float(lo) if lo is not None else None,
                vmax=float(hi) if hi is not None else None,
            )
            p.update(color_scale._color_settings(obj))
        if kind == "image" and hasattr(obj, "get_interpolation"):
            p["interpolation"] = obj.get_interpolation()
        return p
    if kind == "patch":
        p = _patch_props(obj)
        if type(obj).__name__ == "Poly3DCollection":
            order = getattr(getattr(obj, "_zsortfunc", None), "__name__", "average")
            p.update(
                surfaceMode="source",
                meshColor=p["edgecolor"] if p["edgecolor"] not in (None, "none") else "#354d65",
                meshWidth=p["linewidth"] or 0.5,
                meshStyle=p["linestyle"] if p["linestyle"] in ("-", "--", "-.", ":") else "-",
                depthSort={"amin": "min", "amax": "max"}.get(order, order),
            )
            p.update(getattr(obj, "_pfe_surface_style", {}))
        if hasattr(obj, "_pfe_level_grid"):
            p["levelDensity"] = getattr(obj, "_pfe_level_density", "1")
        if hasattr(obj, "_pfe_vectors"):
            spec = obj._pfe_vectors[2]
            p.update(
                vectorLength=spec["length"],
                headRatio=spec["arrow_length_ratio"],
                pivot=spec["pivot"],
                normalize=spec["normalize"],
            )
        if isinstance(obj, Collection) and obj.get_array() is not None:
            p.pop("facecolor", None)
            p.pop("edgecolor", None)
            if not isinstance(obj, ContourSet) or obj.colors is None:
                lo, hi = obj.get_clim()
                p.update(cmap=obj.get_cmap().name, vmin=lo, vmax=hi)
                p.update(color_scale._color_settings(obj))
        return p
    if kind == "bar":
        p = {"label": obj.get_label()}
        if obj.patches:
            rows = [_patch_props(patch) for patch in obj.patches]
            for key, value in rows[0].items():
                if key != "label":
                    p[key] = value if all(row[key] == value for row in rows) else None
        return p
    if kind == "legend":
        text = obj.get_texts()[0] if obj.get_texts() else obj.get_title()
        dx, dy = getattr(obj, "_pfe_offset", (0, 0))
        loc = next((key for key, value in obj.codes.items() if value == obj._loc), "upper right")
        return {
            "dx": dx,
            "dy": dy,
            "size": float(text.get_fontsize()),
            "family": ", ".join(text.get_fontfamily()),
            "color": _color(text.get_color()),
            "weight": text.get_fontweight(),
            "ncols": int(obj._ncols),
            "title": obj.get_title().get_text(),
            "titlesize": float(obj.get_title().get_fontsize()),
            "titlefamily": ", ".join(obj.get_title().get_fontfamily()),
            "style": text.get_fontstyle(),
            "entryfamilies": getattr(obj, "_pfe_entryfamilies", ""),
            "mathfamily": text.get_math_fontfamily(),
            "frame": bool(obj.get_frame_on()),
            "facecolor": _color(obj.get_frame().get_facecolor()),
            "edgecolor": _color(obj.get_frame().get_edgecolor()),
            "framealpha": obj.get_frame().get_alpha(),
            "loc": loc,
            "labels": "\n".join(x.get_text() for x in obj.get_texts()),
            "visible": bool(obj.get_visible()),
            "zorder": float(obj.get_zorder()),
        }
    if kind == "colorbar":
        box = obj.ax.get_position()
        axis = obj.ax.yaxis if obj.orientation == "vertical" else obj.ax.xaxis
        tick = _tick_props(axis)
        lo, hi = obj.mappable.get_clim()
        return {
            "x": float(box.x0),
            "y": float(1 - box.y1),
            "w": float(box.width),
            "h": float(box.height),
            "cmap": obj.mappable.get_cmap().name,
            "vmin": float(lo) if lo is not None else None,
            "vmax": float(hi) if hi is not None else None,
            "label": axis.label.get_text(),
            "labelsize": float(axis.label.get_fontsize()),
            "family": ", ".join(axis.label.get_fontfamily()),
            "tickfamily": tick["family"],
            "mathfamily": axis.label.get_math_fontfamily(),
            "ticksize": tick["size"],
            "tickcolor": tick["color"],
            "tickpad": tick["pad"],
            "step": tick["step"],
            "visible": bool(obj.ax.get_visible()),
            "orientation": obj.orientation,
            **color_scale._color_settings(obj.mappable),
        }
    if kind in ("vline", "hline", "vspan", "hspan", "pointlabel", "scalebar", "inset"):
        p = dict(obj._pfe_new_props)
        p.pop("kind", None)
        if kind in ("vline", "hline"):
            p.update(
                color=_color(obj.get_color()),
                linewidth=float(obj.get_linewidth()),
                linestyle=obj.get_linestyle(),
                alpha=_alpha(obj),
                visible=bool(obj.get_visible()),
                zorder=float(obj.get_zorder()),
            )
        elif kind in ("vspan", "hspan"):
            p.update({k: v for k, v in _patch_props(obj).items() if k not in ("label", "hatch")})
        elif kind == "pointlabel":
            p.setdefault("arrowStyle", "->")
            p.setdefault("headSize", 12)
            p.setdefault("curvature", 0)
            p.update(
                _text_props(obj), zorder=float(obj.get_zorder()), arrow=obj.arrow_patch is not None
            )
            p.setdefault("autoText", False)
        elif kind == "scalebar":
            bar, text = obj.size_bar.get_children()[0], obj.txt_label._text
            p["showLabel"] = bool(obj.txt_label.get_visible())
            p.update(
                color=_color(bar.get_edgecolor()),
                linewidth=float(bar.get_linewidth()),
                size=float(text.get_fontsize()),
                family=", ".join(text.get_fontfamily()),
                mathfamily=text.get_math_fontfamily(),
                weight=text.get_fontweight(),
                text=str(p.get("text") or ""),
                alpha=_alpha(obj),
                visible=bool(obj.get_visible()),
                zorder=float(obj.get_zorder()),
            )
        else:
            p.update(
                xmin=float(obj.get_xlim()[0]),
                xmax=float(obj.get_xlim()[1]),
                ymin=float(obj.get_ylim()[0]),
                ymax=float(obj.get_ylim()[1]),
                xscale=obj.get_xscale(),
                yscale=obj.get_yscale(),
                visible=bool(obj.get_visible()),
                zorder=float(obj.get_zorder()),
            )
            p.setdefault("size", 7)
            p.setdefault("color", "#333333")
            p.setdefault("linewidth", 0.8)
            p.setdefault("linestyle", "-")
            p.setdefault("xside", "auto")
            p.setdefault("yside", "auto")
            p.setdefault("xreverse", False)
            p.setdefault("yreverse", False)
            p.setdefault("facecolor", _color(obj.get_facecolor()))
            for option in ("showBox", "connectors", "ticks"):
                p.setdefault(option, True)
        return p
    if kind == "panel":
        return {k: v for k, v in obj._pfe_new_props.items() if k != "kind"}
    if kind in ("note", "arrow", "segment", "rect", "ellipse"):
        p = dict(obj._pfe_new_props)
        if kind == "arrow":
            p.setdefault("arrowStyle", "->")
            p.setdefault("headSize", 12)
            p.setdefault("curvature", 0)
        p.pop("kind", None)
        if kind == "note":
            text = _text_props(obj)
            if "panel" not in p:
                text.pop("dx", None)
                text.pop("dy", None)
            p.update(text)
        else:
            p.update(
                color=_color(obj.get_edgecolor()),
                facecolor=_color(obj.get_facecolor()),
                linewidth=float(obj.get_linewidth()),
                linestyle=obj.get_linestyle(),
                alpha=_alpha(obj),
                visible=bool(obj.get_visible()),
                zorder=float(obj.get_zorder()),
            )
        return p
    return {}


def _decimate_vertices(points, limit, required=()):
    """Select display extrema in ordered buckets; never edit the input array."""
    count = len(points)
    if count <= limit:
        return points
    mandatory = np.unique(np.r_[0, count - 1, required]).astype(np.intp)
    remaining = limit - len(mandatory)
    if remaining <= 0:
        return points[mandatory[:limit]]
    buckets = remaining // 4
    if buckets:
        inner = points[1:-1]
        block = max(1, math.ceil(len(inner) / buckets))
        buckets = math.ceil(len(inner) / block)
        pad = buckets * block - len(inner)
        grouped = (np.pad(inner, ((0, pad), (0, 0)), mode="edge") if pad else inner).reshape(
            buckets, block, 2
        )
        offsets = np.arange(buckets)[:, None] * block + 1
        candidates = np.r_[
            (np.argmin(grouped, axis=1) + offsets).ravel(),
            (np.argmax(grouped, axis=1) + offsets).ravel(),
        ]
        indices = np.unique(np.r_[mandatory, candidates[candidates < count - 1]])
    else:
        # A tiny allocation still keeps the most prominent off-chord feature.
        delta = points[-1] - points[0]
        relative = points - points[0]
        score = np.abs(relative[:, 0] * delta[1] - relative[:, 1] * delta[0])
        if not np.any(score):
            score = np.sum(relative * relative, axis=1)
        score[mandatory] = -1
        candidates = np.argpartition(score, -remaining)[-remaining:]
        indices = np.unique(np.r_[mandatory, candidates])
    return points[indices]


def _paths(fig, obj, max_points=1500, *, display_xy=None):
    """Bound display-only hit geometry globally, including discontinuous paths.

    Work over NumPy arrays, not one Python object per original data point. The
    buckets preserve x/y minima and maxima in source order, retaining narrow
    peaks which a fixed stride can miss. Omitted runs never share a connector.
    """
    budget = max(0, int(max_points))
    if not budget:
        return []
    path = obj.get_path()
    if display_xy is not None:
        vertices, codes = display_xy, None
    elif path.codes is None:
        vertices = np.asarray(obj.get_transform().transform(path.vertices), dtype=float)
        codes = None
    else:
        display = obj.get_transform().transform_path(path).cleaned(curves=False, simplify=False)
        vertices, codes = display.vertices, display.codes
        closed = codes == 79  # CLOSEPOLY's placeholder is not a rendered point.
        if np.any(closed):
            vertices = vertices.copy()
            origins = np.maximum.accumulate(np.where(codes == 1, np.arange(len(codes)), 0))
            vertices[closed] = vertices[origins[closed]]
    if not len(vertices):
        return []
    valid = np.all(np.isfinite(vertices), axis=1)
    moves = np.zeros(len(vertices), dtype=bool) if codes is None else codes == 1
    if codes is not None:
        valid &= codes != 0
    marker_only = isinstance(obj, rt.Line2D) and obj.get_linestyle() in ("None", "none", "", " ")
    if marker_only:
        moves = valid.copy()
    clip = obj.get_clip_box() if getattr(obj, "get_clip_on", lambda: False)() else None
    if clip is not None:
        pad = (
            max(
                float(getattr(obj, "get_linewidth", lambda: 0)()),
                float(getattr(obj, "get_markersize", lambda: 0)()),
            )
            * fig.dpi
            / 144
            + 1
        )
        left, bottom, right, top = clip.extents + [-pad, -pad, pad, pad]
        inside = (
            valid
            & (vertices[:, 0] >= left)
            & (vertices[:, 0] <= right)
            & (vertices[:, 1] >= bottom)
            & (vertices[:, 1] <= top)
        )
        if marker_only:
            valid = inside
        else:
            # Retain both ends even if the line crosses the entire frame.
            edge = valid[:-1] & valid[1:] & ~moves[1:]
            edge &= (np.maximum(vertices[:-1, 0], vertices[1:, 0]) >= left) & (
                np.minimum(vertices[:-1, 0], vertices[1:, 0]) <= right
            )
            edge &= (np.maximum(vertices[:-1, 1], vertices[1:, 1]) >= bottom) & (
                np.minimum(vertices[:-1, 1], vertices[1:, 1]) <= top
            )
            valid &= inside | np.r_[edge, False] | np.r_[False, edge]
    # Short marker series need one hit target per point. Avoid constructing
    # a NumPy slice, allocation and decimation budget for each individual dot.
    if marker_only and len(vertices) <= budget:
        points = vertices[valid]
        points[:, 0] /= fig.bbox.width
        points[:, 1] = 1 - points[:, 1] / fig.bbox.height
        return points.reshape(-1, 1, 2).tolist()
    if codes is None and not marker_only and len(vertices) <= budget and valid.all():
        points = vertices.copy()
        points[:, 0] /= fig.bbox.width
        points[:, 1] = 1 - points[:, 1] / fig.bbox.height
        return [points.tolist()]
    starts = np.flatnonzero(valid & (np.r_[True, ~valid[:-1]] | moves))
    ends = np.flatnonzero(valid & (np.r_[~valid[1:], True] | np.r_[moves[1:], False])) + 1
    lengths = ends - starts
    if not len(starts):
        return []
    if budget == 1:
        x, y = vertices[starts[0]]
        return [[[float(x / fig.bbox.width), float(1 - y / fig.bbox.height)]]]
    required = {}
    selected = np.arange(len(starts))
    if int(lengths.sum()) > budget:
        valid_indices = np.flatnonzero(valid)
        finite = vertices if np.all(valid) else vertices[valid]
        extreme_offsets = np.unique(np.r_[np.argmin(finite, axis=0), np.argmax(finite, axis=0)])
        extreme_indices = valid_indices[extreme_offsets]
        extreme_runs = np.searchsorted(starts, extreme_indices, side="right") - 1
        for run, index in zip(extreme_runs, extreme_indices):
            required.setdefault(int(run), []).append(int(index - starts[run]))
        minimum = np.minimum(lengths, 2)
        extra_required = sum(
            len(set(indices) - {0, int(lengths[run]) - 1}) for run, indices in required.items()
        )
        if int(minimum.sum()) + extra_required > budget:
            if budget < 12:
                selected = np.linspace(
                    0, len(starts) - 1, min(len(starts), max(1, budget // 2)), dtype=int
                )
                required = {}
            else:
                count = max(1, int((budget - 12) / float(minimum.mean())))
                count = min(count, len(starts))
                while True:
                    selected = np.unique(np.linspace(0, len(starts) - 1, count, dtype=int))
                    cost = int(minimum[selected].sum())
                    if cost <= budget - 12 or count == 1:
                        break
                    count = max(1, min(count - 1, int(count * (budget - 12) / cost)))
                selected = np.unique(np.r_[selected, list(required)])
    allocations = []
    for run in selected:
        allocations.append(len({0, int(lengths[run]) - 1, *required.get(int(run), ())}))
    allocations = np.asarray(allocations, dtype=int)
    remaining = budget - int(allocations.sum())
    capacity = lengths[selected] - allocations
    if remaining > 0 and int(capacity.sum()) > 0:
        shares = min(remaining, int(capacity.sum())) * capacity / capacity.sum()
        additions = np.floor(shares).astype(int)
        leftover = min(remaining, int(capacity.sum())) - int(additions.sum())
        if leftover:
            additions[np.argsort(-(shares - additions), kind="stable")[:leftover]] += 1
        allocations += additions
    result = []
    for run, allocation in zip(selected, allocations):
        if allocation <= 0:
            continue
        points = _decimate_vertices(
            vertices[starts[run] : ends[run]], int(allocation), required.get(int(run), ())
        ).copy()
        points[:, 0] /= fig.bbox.width
        points[:, 1] = 1 - points[:, 1] / fig.bbox.height
        result.append(points.tolist())
    return result


def _output_hints(kind, obj, node):
    """Describe per-artist vector output. Never thin the actual data for export."""
    if kind not in _RASTER_KINDS or (kind == "image" and not isinstance(obj, QuadMesh)):
        return
    items = obj.patches if kind == "bar" else (obj,)
    if not items or not all(getattr(item.draw, "_supports_rasterization", False) for item in items):
        return
    flags = {bool(item.get_rasterized()) for item in items}
    node["props"]["rasterized"] = next(iter(flags)) if len(flags) == 1 else None
    axes = items[0].axes
    if axes is not None:
        threshold = axes.get_rasterization_zorder()
        if threshold is not None and any(item.get_zorder() <= threshold for item in items):
            node["axesRasterization"] = True
    if kind == "line":
        count = len(obj.get_xdata(orig=False))
    elif kind == "scatter":
        count = len(obj.get_offsets())
    elif kind == "image" and obj.get_array() is not None:
        count = math.prod(obj.get_array().shape[:2])
    elif kind == "bar":
        count = len(items)
    else:
        return
    node["vectorElements"] = int(count)


def _short_lines(records, only):
    """Transform short paths sharing an axes in batches, keeping each ID and point."""
    if len(records) < 64:
        return {}
    from matplotlib.axes import Axes

    batches = {}
    result = {}

    def flush(ax, lines):
        if len(lines) >= 32:
            xy = ax.transData.transform(np.concatenate([v for _, v in lines]))
            start = 0
            for key, vertices in lines:
                end = start + len(vertices)
                result[key] = xy[start:end]
                start = end
        lines.clear()

    for key, kind, line, _, _ in records:
        if kind != "line" or (only is not None and key not in only):
            continue
        ax = line.axes
        if (
            type(line) is not rt.Line2D
            or type(ax) is not Axes
            or line.get_transform() is not ax.transData
            or line.get_drawstyle() != "default"
            or "get_window_extent" in vars(line)
            or ax.get_xscale() not in ("linear", "log")
            or ax.get_yscale() not in ("linear", "log")
        ):
            continue
        path = line.get_path()
        if (path.codes is None and 0 < len(path.vertices) <= 64
                and np.array_equal(path.vertices, line.get_xydata())):
            lines = batches.setdefault(ax, [])
            lines.append((key, path.vertices))
            if len(lines) == 512:
                flush(ax, lines)
    for ax, lines in batches.items():
        flush(ax, lines)
    return result


def describe(fig, *, records=None, only=None):
    """Return JSON-ready scene nodes after a full-figure Agg draw."""
    if not hasattr(fig.canvas, "get_renderer"):
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        FigureCanvasAgg(fig)
    renderer = fig.canvas.get_renderer()
    if records is None:
        records = _index_records(fig)
    object_ids = {id(obj): key for key, _, obj, _, _ in records}
    errors = _error_parts(fig)
    from .scene_arrays import marker_nodes

    markers = marker_nodes(fig, records, only, errors)
    short = _short_lines([r for r in records if r[0] not in markers] if markers else records, only)
    color_cache = {}
    norm_ids = {}
    for key, kind, obj, _, _ in records:
        if (
            kind in ("image", "scatter") or (kind == "patch" and isinstance(obj, Collection))
        ) and obj.get_array() is not None:
            norm_ids.setdefault(id(obj.norm), []).append(key)
        elif kind == "colorbar":
            canonical = object_ids.get(id(obj.mappable), key)
            shared = norm_ids.setdefault(id(obj.mappable.norm), [])
            if canonical not in shared:
                shared.append(canonical)
    nodes = []
    for key, kind, obj, parent, name in records:
        # Keep cross-panel references and shared normalizations above, even
        # when only the hit geometry of one moved panel needs refreshing.
        if only is not None and key not in only:
            continue
        if key in markers:
            nodes.append(markers[key])
            continue
        target = obj.ax if kind == "colorbar" else obj
        scatter_points = _scatter_points(obj) if kind == "scatter" else None
        tick_boxes = [] if kind == "ticks" else None
        display_xy = short.get(key)
        if display_xy is not None:
            # Match Line2D.get_window_extent, including marker padding.
            box = Bbox.null()
            box.update_from_data_xy(display_xy, ignore=True)
            if obj._marker:
                box = box.padded(obj.get_markersize() / 72.0 * fig.dpi * 0.5)
        elif kind == "figure":
            box = fig.bbox
        else:
            box = _extent(fig, target, renderer, points=scatter_points, tick_boxes=tick_boxes)
        props = _props(fig, kind, obj)
        node = {
            "id": key,
            "kind": kind,
            "name": str(name),
            "parent": parent,
            "box": _box(fig, box),
            "props": props,
            "move": None,
            "resize": False,
        }
        _output_hints(kind, obj, node)
        if (isinstance(obj, Collection) and getattr(obj.axes, "name", None) == "3d"
                and getattr(obj.axes, "computed_zorder", False)):
            node["autoDepthOrder"] = True
        if kind == "legend" and key.startswith("new:") and obj.texts:
            node["name"] = obj.texts[0].get_text()
        if kind == "legend" and not key.startswith("new:") and obj.get_visible():
            rows = [row for col in obj._legend_handle_box.get_children() for row in col.get_children()]
            if len(rows) == len(obj.texts) and len(rows) > 1:
                owner = obj.axes if obj.axes is not None else fig
                transform = owner.transAxes if owner is not fig else fig.transFigure
                parts = []
                for index, (row, label) in enumerate(zip(rows, obj.texts)):
                    rect = row.get_window_extent(renderer).transformed(transform.inverted())
                    parts.append({"entryIndex": index, "panelName": label.get_text(),
                                  "x": float(rect.x0), "y": float(1 - rect.y1)})
                node["legendParts"] = parts
                title = obj.get_title()
                if title.get_visible() and title.get_text():
                    tx, ty, _, _ = _box(fig, title.get_window_extent(renderer))
                    node["legendTitle"] = {"x": tx, "y": ty, "text": title.get_text(),
                                           "color": _color(title.get_color()), "size": title.get_fontsize(),
                                           "family": ", ".join(title.get_fontfamily()), "weight": title.get_weight()}
        if kind in ("line", "bar", "patch", "scatter") and str(props.get("label", "")).startswith(
            "_"
        ):
            props["label"] = ""
        if id(obj) in errors:
            node["name"], node["typeName"], node["errorSeries"], props["label"] = errors[id(obj)]
            if node["typeName"] in ("Error bars", "Measurements"):
                props["errorStyle"] = getattr(obj, "_pfe_error_style", "source")
        elif kind == "line" and obj.axes is None:
            node["move"] = "offset"
            node["typeName"] = "Figure marker" if props["linestyle"] == "none" else "Figure line"
        elif kind == "line" and obj.axes.name == "rectilinear":
            for dim in ("x", "y"):
                if obj.get_transform() is not getattr(obj.axes, "get_" + dim + "axis_transform")():
                    continue
                data = getattr(obj, "get_" + dim + "data")(orig=False)
                if len(data) == 2 and data[0] == data[1] and np.isfinite(data[0]):
                    node["typeName"] = "Vertical guide" if dim == "x" else "Horizontal guide"
                    if not _name(obj, ""):
                        node["name"] = f"{dim.upper()} guide · {data[0]:.6g}"
                break
        elif kind == "scatter" and not _name(obj, ""):
            count = len(obj.get_offsets())
            node["name"] = f"{name} · {count:,} point" + ("" if count == 1 else "s")
        elif kind == "patch" and getattr(getattr(obj, "axes", None), "name", None) == "3d":
            if isinstance(obj, ContourSet):
                node["typeName"] = "3D contours"
            elif type(obj).__name__ == "Line3DCollection":
                node["typeName"] = "3D vector field" if hasattr(obj, "_pfe_vectors") else "3D segments"
            elif type(obj).__name__ == "Poly3DCollection":
                node["typeName"] = "3D surface"
                if str(name).startswith("Fill "):
                    node["name"] = "Surface " + str(name)[5:]
        elif kind in ("xlabel", "ylabel", "ticks") and str(parent).startswith("cb"):
            node["typeName"] = "Colorbar ticks" if kind == "ticks" else "Colorbar label"
        elif kind == "colorbar":
            node["colorSource"] = object_ids.get(id(obj.mappable))
        if kind in ("axes", "inset"):
            from .ranges import range_info

            try:
                node["rangeInfo"] = range_info(obj)
            except (AttributeError, KeyError, TypeError, ValueError):
                node["rangeInfo"] = {"projection": obj.name}
        if kind in ("image", "scatter", "colorbar") or (kind == "patch" and "cmap" in props):
            mapped = obj.mappable if kind == "colorbar" else obj
            if id(mapped) not in color_cache:
                info = color_scale._color_info(mapped)
                shared = norm_ids.get(id(mapped.norm), [])
                if len(shared) > 1:
                    info["shared"] = list(shared)
                color_cache[id(mapped)] = info
            node["colorInfo"] = dict(color_cache[id(mapped)])
        if "cmap" in props:
            mapped = obj.mappable if kind == "colorbar" else obj
            colors = mapped.get_cmap()
            node["mapSample"] = [mcolors.to_hex(c) for c in colors(np.linspace(0, 1, 12))]
            if isinstance(mapped.norm, mcolors.BoundaryNorm):
                node["mapBins"] = int(mapped.norm.Ncmap)
        if tick_boxes is not None:
            node["labelBoxes"] = tick_boxes
        if kind == "note" and "panel" in props:
            node["move"] = "offset"
        elif kind in ("axes", "colorbar", "panel", "note", "arrow", "segment", "rect", "ellipse"):
            node.update(move="position", resize=kind != "note")
        elif kind in ("text", "annotation", "title", "xlabel", "ylabel", "zlabel", "legend"):
            node["move"] = "offset"
        elif (
            kind == "ticks" and obj.axes.name != "3d" and node["box"][2] > 0 and node["box"][3] > 0
        ):
            node["move"] = "offset"
            node["moveAxis"] = "y" if props["axis"] == "x" else "x"
        if kind == "line":
            node["paths"] = _paths(fig, obj, display_xy=display_xy)
            # _error_parts already indexed every measurement and cap by
            # identity. A scan through all containers per line is quadratic.
            if id(obj) in errors or obj.axes is None or obj.get_transform() is not obj.axes.transData:
                node["styleProtected"] = True
        elif kind == "scatter":
            points = scatter_points
            node["points"] = [
                [float(x / fig.bbox.width), float(1 - y / fig.bbox.height)]
                for x, y in points[:: max(1, math.ceil(len(points) / 2500))]
                if np.isfinite(x) and np.isfinite(y)
            ]
        elif kind in ("arrow", "segment"):
            node["paths"] = _paths(fig, obj)
        elif kind in ("vline", "hline", "vspan", "hspan"):
            node.update(
                move="data",
                resize=False,
                moveAxis="x" if kind.startswith("v") else "y",
                styleProtected=True,
            )
            node["clipBox"] = _box(fig, obj.axes.bbox)
            if kind.endswith("line"):
                node["paths"] = _paths(fig, obj)
        elif kind in ("pointlabel", "scalebar"):
            node.update(move="offset", resize=False, styleProtected=True)
            if hasattr(obj, "_pfe_sample_warning"):
                node["sampleWarning"] = obj._pfe_sample_warning
        elif kind == "inset":
            node.update(move="inset", resize=True, styleProtected=True)
        elif kind == "colorbar":
            node["linkedId"] = object_ids.get(id(obj.mappable))
        elif kind == "axes":
            node["sharedX"] = [
                object_ids[id(peer)]
                for peer in obj.get_shared_x_axes().get_siblings(obj)
                if peer is not obj and id(peer) in object_ids
            ]
            node["sharedY"] = [
                object_ids[id(peer)]
                for peer in obj.get_shared_y_axes().get_siblings(obj)
                if peer is not obj and id(peer) in object_ids
            ]
            if obj.name == "3d":
                node["sharedZ"] = [
                    object_ids[id(peer)]
                    for peer in obj._shared_axes["z"].get_siblings(obj)
                    if peer is not obj and id(peer) in object_ids
                ]
        if kind in ("line", "scatter", "image", "patch") and obj.get_clip_on():
            clip = obj.get_clip_box()
            if clip is not None:
                node["clipBox"] = _box(fig, clip)
        if isinstance(obj, Collection):
            node["scalarMapped"] = obj.get_array() is not None
        nodes.append(node)
    return nodes


for _typographic_kind in ("text", "ticks", "legend", "new", "colorbar"):
    _PROPS[_typographic_kind].add("mathfamily")


def math_label(value):
    """Accept pasted Python raw strings and concise TeX delimiters as plain data."""

    def line(s):
        if len(s) >= 3 and s[0] in "rR" and s[1] in ("'", '"') and s[-1] == s[1] and "$" in s:
            s = s[2:-1]
        if s.startswith(("r$", "R$")) and s.endswith("$") and len(s) > 3:
            s = s[1:]
        if s.startswith("$$") and s.endswith("$$") and len(s) > 4:
            s = s[1:-1]
        return s

    return "\n".join(line(s) for s in value.split("\n"))


def _validate(p, kind):
    if not isinstance(p, dict):
        raise TypeError("Artist edits must be a property dictionary")
    allowed = _PROPS[kind]
    result = {}
    for key, value in p.items():
        if key not in allowed:
            raise ValueError(f"Unsupported {kind} property {key!r}")
        if value is None:
            continue
        if key in _BOOL:
            if type(value) is not bool:
                raise TypeError(f"{key} must be a boolean")
        elif key in _STR:
            if not isinstance(value, str):
                raise TypeError(f"{key} must be a string")
        elif key in _POLYMORPHIC:
            if not isinstance(value, (str, int, float)) or isinstance(value, bool):
                raise TypeError(f"{key} must be a string or number")
        elif (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            raise TypeError(f"{key} must be a finite number")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"{key} must be finite")
        if (
            key
            in (
                "width",
                "height",
                "w",
                "h",
                "size",
                "markersize",
                "markeredgewidth",
                "linewidth",
                "spinewidth",
                "gridwidth",
                "length",
                "ticksize",
                "labelsize",
                "titlesize",
                "ncols",
            )
            and isinstance(value, (int, float))
            and value < 0
            and kind != "new"
        ):
            raise ValueError(f"{key} must be nonnegative")
        if (
            key in ("width", "height", "w", "h")
            and value == 0
            and kind in ("figure", "axes", "colorbar")
        ):
            raise ValueError(f"{key} must be positive")
        if key in ("alpha", "framealpha", "gridalpha") and not 0 <= value <= 1:
            raise ValueError(f"{key} must be between zero and one")
        if key in ("xfit", "yfit", "zfit") and value not in ("data", "window"):
            raise ValueError(f"{key} must be data or window")
        if key in ("xmargin", "ymargin", "zmargin") and not 0 <= value <= 2:
            raise ValueError(f"{key} must be between zero and two")
        if key == "length" and value <= 0 and kind == "new":
            raise ValueError("Scale bar length must be positive")
        if key in ("xlinthresh", "ylinthresh", "zlinthresh") and value <= 0:
            raise ValueError("Use a positive SymLog threshold.")
        if key == "zscale" and value not in ("linear", "log", "symlog"):
            raise ValueError("Use linear, log or symlog for the Z scale.")
        if key == "orientation" and value not in ("x", "y"):
            raise ValueError("Scale bar orientation must be x or y")
        if key == "normMode" and value not in ("linear", "log", "twoslope", "symlog"):
            raise ValueError("Color normalization must be linear, log, twoslope, or symlog")
        if key == "cfit" and value not in ("data", "symmetric"):
            raise ValueError("Color fit must be data or symmetric")
        if key == "linthresh" and value <= 0:
            raise ValueError("Symmetric-log linthresh must be positive")
        if key == "projection" and value not in ("ortho", "persp"):
            raise ValueError("Choose orthographic or perspective projection.")
        if key == "meshSize" and (type(value) is not int or not 8 <= value <= 180):
            raise ValueError("Choose 8 to 180 surface samples per axis.")
        if key == "markevery" and (type(value) is not int or value < 1):
            raise ValueError("Marker spacing must be a positive whole number.")
        if key == "zAspect" and not 0.05 <= value <= 5:
            raise ValueError("Z aspect must be between 0.05 and 5.")
        if key == "pivot" and value not in ("tail", "middle", "tip"):
            raise ValueError("Choose tail, middle or tip.")
        if key == "errorStyle" and value not in ("bars", "caps", "dots", "triangles", "band", "hidden"):
            raise ValueError("Choose an uncertainty style.")
        if key == "surfaceMode" and value not in ("source","solid","mesh","both"):
            raise ValueError("Choose a surface display mode.")
        if key == "depthSort" and value not in ("average","min","max"):
            raise ValueError("Choose a depth sorting method.")
        if key == "levelDensity" and value not in ("1","2","4"):
            raise ValueError("Choose one, two or four contour intervals.")
        if key == "meshWidth" and not 0 <= value <= 200:
            raise ValueError("Choose a mesh width between zero and 200 points.")
        if key == "arrowStyle" and value not in ("->", "<-", "<->", "-|>", "<|-", "<|-|>", "-"):
            raise ValueError("Choose an arrowhead style.")
        if key == "headRatio" and not 0 <= value <= 1:
            raise ValueError("Choose an arrowhead ratio from 0 to 1.")
        if key in ("vectorLength", "headSize") and not 0 < value <= 1e6:
            raise ValueError("Choose a positive arrow length or size.")
        if key == "curvature" and abs(value) > 2:
            raise ValueError("Choose a curvature from -2 to 2.")
        if key in {"text", "labels", "title", "label", "zLabel"}:
            value = math_label(value)
        if key in {"family", "titlefamily", "tickfamily"} and not any(
            x.strip() for x in value.split(",")
        ):
            raise ValueError("Choose a font family.")
        result[key] = value
    return result


def _normalized_kind(kind):
    return "text" if kind in ("annotation", "title", "xlabel", "ylabel", "zlabel") else kind


def _manual_keys(kind):
    if kind in ("axes", "colorbar"):
        return {"x", "y", "w", "h"}
    if kind in ("text", "legend", "ticks"):
        return {"dx", "dy"}
    if kind is None:
        return {"x", "y", "w", "h", "dx", "dy"}
    return set()


def _refresh_colorbars(fig, mappables):
    for ax in fig.axes:
        if hasattr(ax, "_colorbar"):
            cb = ax._colorbar
            if cb.mappable in mappables:
                cb.update_normal(cb.mappable)


def apply_edits(fig, edits, *, mapping=None):
    """Apply sparse style edits in place and report invalid or missing targets.

    Replay against a pristine figure.  Artist coordinates and data arrays are
    never assigned.  Offsets are relative to each figure's native placement.
    """
    if not isinstance(edits, dict):
        raise TypeError("edits must be a dictionary keyed by artist ID")
    # Direct Python calls should use the same visual values as a saved edit.
    edits = clean_edits(edits, for_storage=True)
    if mapping is None:
        mapping = artist_map(fig)
    sources = rt._legend_sources(fig)
    warnings = []
    planned = []
    priority = {
        "figure": 0,
        "axes": 1,
        "line": 2,
        "scatter": 2,
        "image": 2,
        "bar": 2,
        "patch": 2,
        "colorbar": 3,
        "ticks": 4,
        "text": 5,
        "legend": 6,
        "new": 7,
    }
    for key, p in edits.items():
        try:
            if not isinstance(key, str):
                raise TypeError("Artist ID must be a string")
            kind = "new" if key.startswith("new:") else rt._kind(mapping[key])
            if (
                kind == "axes"
                and _SPATIAL_LIMITS.intersection(p)
                and mapping[key].name != "3d"
                and not p.get("surface", hasattr(mapping[key], "_pfe_surface_axes"))
            ):
                raise ValueError("Z limits require a 3D view.")
            planned.append((priority[kind], key, kind, _validate(p, kind)))
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            warnings.append(f"{key}: {exc}")
    override_labels = []
    mappables = []
    legend_changes = []
    manual, automatic = [], []
    new_specs = {}
    fit_specs = {}
    color_specs = {}
    for order, key, kind, p in planned:
        if kind == "new":
            new_specs[key] = p
            continue
        if kind == "axes" and any(k in p for k in ("xfit", "yfit", "zfit")):
            fit_specs[key] = p
        if kind in ("image", "scatter", "colorbar") or isinstance(mapping[key], ContourSet):
            scale = {k: v for k, v in p.items() if k in _COLOR_SCALE_PROPS}
            if scale:
                color_specs[key] = scale
                p = {k: v for k, v in p.items() if k not in _COLOR_SCALE_PROPS}
        keys = _manual_keys(kind)
        base = {k: v for k, v in p.items() if k not in keys}
        placement = {k: v for k, v in p.items() if k in keys}
        if base:
            automatic.append((order, key, kind, base))
        if placement:
            manual.append((order, key, kind, placement))
    planned = automatic
    if (
        any(
            kind == "axes" and {"xmin", "xmax", "ymin", "ymax", "zmin", "zmax"} & p.keys()
            for _, _, kind, p in planned
        )
        or color_specs
    ):
        for _, key, kind, p in planned:
            if kind == "ticks" and (p.get("step", 0) > 0 or str(p.get("values", "")).strip()):
                rt._reserve_ticks(mapping[key])
    if color_specs or any(
        kind in ("scatter", "image", "colorbar", "patch")
        and any(k in p for k in ("cmap", "vmin", "vmax"))
        for _, _, kind, p in planned
    ):
        rt._prepare_colorbars(fig)
    if color_specs:
        try:
            mappables.extend(rt._edit_color_scales(fig, color_specs))
            legend_changes.extend(
                (obj, {"vmin": obj.norm.vmin, "vmax": obj.norm.vmax}) for obj in mappables
            )
        except (
            ValueError,
            TypeError,
            AttributeError,
            KeyError,
            RuntimeError,
            OverflowError,
        ) as exc:
            warnings.append(f"Color scale: {exc}")
    for _, key, kind, p in sorted(planned, key=lambda row: (row[0], row[1])):
        try:
            if kind != "new":
                obj = mapping[key]
                rt._edit_existing(fig, obj, p)
                if kind in ("line", "scatter", "bar", "patch"):
                    legend_changes.append((obj, p))
                if kind in ("scatter", "image", "colorbar") and any(
                    k in p for k in ("cmap", "vmin", "vmax")
                ):
                    mappables.append(obj.mappable if kind == "colorbar" else obj)
                    if kind == "colorbar":
                        legend_changes.append(
                            (
                                obj.mappable,
                                {k: v for k, v in p.items() if k in ("cmap", "vmin", "vmax")},
                            )
                        )
                if kind == "legend" and "labels" in p:
                    override_labels.append(obj)
        except (
            ValueError,
            TypeError,
            AttributeError,
            IndexError,
            KeyError,
            RuntimeError,
            OverflowError,
        ) as exc:
            warnings.append(f"{key}: {exc}")
    if mappables:
        _refresh_colorbars(fig, mappables)
    if legend_changes:
        rt._sync_legends(sources, legend_changes, override_labels)
    if fit_specs:
        try:
            rt._apply_fits(fig, fit_specs)
        except (
            ValueError,
            TypeError,
            AttributeError,
            IndexError,
            KeyError,
            RuntimeError,
            OverflowError,
        ) as exc:
            warnings.append(f"Range fit: {exc}")
    refresh_insets = (bool(automatic) or bool(color_specs)) and any(
        getattr(item, "_pfe_new_props", {}).get("kind") == "inset" for item in mapping.values()
    )
    if new_specs or refresh_insets:
        try:
            ordered = rt._overlay_specs(fig, new_specs, refresh_insets)
        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            warnings.append(f"Overlays: {exc}")
            ordered = []
        for key, p in ordered:
            try:
                rt._new(fig, key, p)
            except (
                ValueError,
                TypeError,
                AttributeError,
                IndexError,
                KeyError,
                RuntimeError,
                OverflowError,
            ) as exc:
                warnings.append(f"{key}: {exc}")
    if manual:
        rt._freeze_layout(fig)
        for _, key, kind, p in sorted(manual, key=lambda row: (row[0], row[1])):
            try:
                rt._edit_existing(fig, mapping[key], p)
            except (
                ValueError,
                TypeError,
                AttributeError,
                IndexError,
                KeyError,
                RuntimeError,
                OverflowError,
            ) as exc:
                warnings.append(f"{key}: {exc}")
    for key, p in edits.items():
        if _CAMERA.intersection(p) and key in mapping and isinstance(mapping[key], rt.Axes):
            try:
                rt._set_camera(fig, mapping[key], _validate(p, "axes"))
            except (
                ValueError,
                TypeError,
                AttributeError,
                IndexError,
                KeyError,
                RuntimeError,
            ) as exc:
                warnings.append(f"{key}: {exc}")
    spatial = {
        key: p
        for _, key, kind, p in planned
        if kind == "axes"
        and _COORDINATE_LIMITS.intersection(p)
        and (mapping[key].name == "3d" or hasattr(mapping[key], "_pfe_surface_axes"))
    }
    if spatial:
        try:
            rt._apply_spatial_limits(fig, spatial)
        except (
            ValueError,
            TypeError,
            AttributeError,
            IndexError,
            KeyError,
            RuntimeError,
            OverflowError,
        ) as exc:
            warnings.append(f"3D limits: {exc}")
    return warnings


def _kind_from_id(key):
    if key == "fig":
        return "figure"
    if re.fullmatch(r"ax\d+", key):
        return "axes"
    if re.fullmatch(r"cb\d+", key):
        return "colorbar"
    if key.startswith("new:"):
        return "new"
    if key.startswith("gid:") and "/" not in key:
        return None
    child = key.rsplit("/", 1)[-1] if key.startswith("gid:") else key.rsplit(":", 1)[-1]
    for prefix, kind in (
        ("line", "line"),
        ("scatter", "scatter"),
        ("image", "image"),
        ("mesh", "image"),
        ("bar", "bar"),
        ("patch", "patch"),
        ("collection", "patch"),
        ("text", "text"),
        ("legend", "legend"),
    ):
        if re.fullmatch(prefix + r"\d+", child):
            return kind
    if child in ("title", "lefttitle", "righttitle", "xlabel", "ylabel", "zlabel", "barlabel"):
        return "text"
    if child in ("xticks", "yticks", "zticks", "barticks"):
        return "ticks"
    return None


# Freeze the worker's runtime sources in case files are updated during a
# session. Only an actual code export pays the AST traversal cost.
_MODULE_TEXT = tuple(
    inspect.getsource(module) for module in (rt, insets, range_math, color_scale, spatial_clip)
)
_REFRESH_TEXT = textwrap.dedent(inspect.getsource(_refresh_colorbars))


@lru_cache(maxsize=1)
def _snapshot_helpers():
    helpers = {}
    for source in _MODULE_TEXT:
        tree = ast.parse(source)
        helpers.update(
            {
                node.name: ast.unparse(node)
                for node in tree.body
                if isinstance(node, ast.FunctionDef)
            }
        )
    helpers["_refresh_colorbars"] = _REFRESH_TEXT
    return helpers


def _helper_source(roots, keys=None, overlay_kinds=None):
    functions = _snapshot_helpers()
    ordered, seen = [], set()

    def visit(name):
        if name in seen:
            return
        seen.add(name)
        source = functions[name]
        if overlay_kinds and name in ("_new", "_publication_overlay", "_remove_overlay"):
            source = overlay_source(source, overlay_kinds)
        if keys is not None:
            source = prune_source(source, keys)
        names = {node.id for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Name)}
        for dep in sorted(names & functions.keys()):
            visit(dep)
        ordered.append(source.rstrip())

    for root in sorted(roots):
        visit(root)
    return "\n\n\n".join(ordered)


def _selector(key):
    """A readable direct access path; setter semantics remain in runtime helpers."""
    if key == "fig":
        return "fig", set()
    if re.fullmatch(r"cb\d+", key):
        return (
            f"[ax._colorbar for ax in fig.axes if hasattr(ax, '_colorbar')][{int(key[2:])}]",
            set(),
        )
    if key.endswith((":barlabel", ":barticks", "/barlabel", "/barticks")):
        parent = key.rsplit("/", 1)[0] if key.startswith("gid:") else key.rsplit(":", 1)[0]
        path, helpers = _selector(parent)
        return f"_colorbar_axis({path})" + (
            ".label" if key.endswith("barlabel") else ""
        ), helpers | {"_colorbar_axis"}
    if key.startswith("gid:"):
        gid, separator, leaf = key[4:].partition("/")
        owner = f"_by_gid(fig, {unquote(gid)!r})"
        helpers = {"_by_gid"}
        if not separator:
            return owner, helpers
        match = re.fullmatch(r"([a-z]+)(\d*)", leaf)
        if not match:
            return f"_resolve(fig, {key!r})", {"_resolve"}
        child, number = match.groups()
        root = "gid"
    else:
        match = re.fullmatch(r"(fig|ax\d+)(?::([a-z]+)(\d*))?", key)
        if not match:
            return f"_resolve(fig, {key!r})", {"_resolve"}
        root, child, number = match.groups()
        owner = "fig" if root == "fig" else f"_axes(fig)[{int(root[2:])}]"
        helpers = set() if root == "fig" else {"_axes"}
    if child is None:
        return owner, helpers
    fixed = {
        "title": ".title",
        "lefttitle": "._left_title",
        "righttitle": "._right_title",
        "xlabel": ".xaxis.label",
        "ylabel": ".yaxis.label",
        "zlabel": ".zaxis.label",
        "xticks": ".xaxis",
        "yticks": ".yaxis",
        "zticks": ".zaxis",
    }
    if child in fixed and not number:
        return owner + fixed[child], helpers
    if not number:
        return f"_resolve(fig, {key!r})", {"_resolve"}
    index = int(number)
    if child == "line":
        if root == "fig":
            return f"_figure_lines(fig)[{index}]", {"_figure_lines"}
        return f"[item for item in {owner}.lines if _native(item)][{index}]", helpers | {"_native"}
    if child == "image":
        return f"[item for item in {owner}.images if _native(item)][{index}]", helpers | {"_native"}
    if child == "mesh":
        return (
            f"[item for item in {owner}.collections if isinstance(item, QuadMesh) and _native(item)][{index}]",
            helpers | {"_native"},
        )
    if child == "scatter":
        return (
            f"[item for item in {owner}.collections if isinstance(item, PathCollection) and _native(item)][{index}]",
            helpers | {"_native"},
        )
    if child == "collection":
        return (
            f"[item for item in {owner}.collections if not isinstance(item, (PathCollection, QuadMesh)) and _native(item)][{index}]",
            helpers | {"_native"},
        )
    if child == "bar":
        return (
            f"[item for item in {owner}.containers if isinstance(item, BarContainer) and _native(item)][{index}]",
            helpers | {"_native"},
        )
    if child == "text":
        return (
            f"[item for item in {owner}.texts if _native(item)][{index}]",
            helpers | {"_native"},
        )
    if child == "legend":
        return f"_legends({owner})[{index}]", helpers | {"_legends"}
    return f"_resolve(fig, {key!r})", {"_resolve"}


def generate_code(edits, *, nodes=None, anchors=None):
    """Create portable, repr-escaped Python source for exactly these edits."""
    if not isinstance(edits, dict):
        raise TypeError("edits must be a dictionary keyed by artist ID")
    if not edits:
        return 'def apply_pyfigedit(fig):\n    """Apply figure styling and return the figure."""\n    return fig\n'
    edits = clean_edits(edits)
    node_kinds = {node["id"]: _normalized_kind(node["kind"]) for node in (nodes or [])}
    kinds = {
        key: ("new" if key.startswith("new:") else node_kinds.get(key, _kind_from_id(key)))
        for key in edits
    }
    clean = {}
    for key, p in edits.items():
        if not isinstance(key, str):
            raise TypeError("Artist ID must be a string")
        kind = kinds[key]
        if kind is None:
            allowed = set().union(*_PROPS.values())
            if not isinstance(p, dict) or set(p) - allowed:
                raise ValueError(f"Invalid properties for {key!r}")
            # A semantic gid may identify any artist.  Validate each property
            # with its canonical type before emitting its literal value.
            clean[key] = {}
            for prop, value in p.items():
                candidate = next(k for k, keys in _PROPS.items() if prop in keys)
                clean[key].update(_validate({prop: value}, candidate))
        else:
            clean[key] = _validate(p, kind)
    priority = {
        "figure": 0,
        "axes": 1,
        "line": 2,
        "scatter": 2,
        "image": 2,
        "bar": 2,
        "patch": 2,
        "colorbar": 3,
        "ticks": 4,
        "text": 5,
        "legend": 6,
        "new": 7,
        None: 2,
    }
    roots = set()
    body = []
    if anchors:
        from .identity import portable_guard

        body.extend(portable_guard(anchors, roots))
    color_specs = {
        key: {k: v for k, v in p.items() if k in _COLOR_SCALE_PROPS}
        for key, p in clean.items()
        if kinds[key] in ("image", "scatter", "colorbar", "patch", None)
        and any(k in p for k in _COLOR_SCALE_PROPS)
    }
    if color_specs or any(
        {"xmin", "xmax", "ymin", "ymax", "zmin", "zmax"} & p.keys()
        for key, p in clean.items()
        if kinds[key] != "new"
    ):
        for key, p in clean.items():
            if kinds[key] == "ticks" and (p.get("step", 0) > 0 or str(p.get("values", "")).strip()):
                selector, selector_roots = _selector(key)
                roots.update(selector_roots)
                roots.add("_reserve_ticks")
                body.append(f"    _reserve_ticks({selector})")
    use_legend_sync = bool(color_specs) or any(
        kind in ("line", "scatter", "bar", "patch", None)
        or (kind == "colorbar" and any(prop in clean[key] for prop in ("cmap", "vmin", "vmax")))
        for key, kind in kinds.items()
    )
    if use_legend_sync:
        roots.update(("_legend_sources", "_sync_legends"))
        body.append("    legend_sources = _legend_sources(fig)")
        body.append("    legend_changes = []")
    body.append("    overridden_legend_labels = []")
    use_mappables = bool(color_specs) or any(
        kind in ("scatter", "image", "colorbar", "patch", None)
        and any(prop in clean[key] for prop in ("cmap", "vmin", "vmax"))
        for key, kind in kinds.items()
    )
    if use_mappables:
        roots.add("_prepare_colorbars")
        body.append("    _prepare_colorbars(fig)")
        body.append("    changed_mappables = []")
    if color_specs:
        roots.add("_set_color_scales")
        body.append("    color_entries = []")
        for key in sorted(color_specs):
            selector, selector_roots = _selector(key)
            roots.update(selector_roots)
            body.append(f"    artist = {selector}")
            body.append(
                f"    color_entries.append((getattr(artist, 'mappable', artist), {color_specs[key]!r}))"
            )
        body.append("    changed_mappables.extend(_set_color_scales(fig, color_entries))")
        body.append(
            "    legend_changes.extend((artist, {'vmin': artist.norm.vmin, 'vmax': artist.norm.vmax}) for artist in changed_mappables)"
        )
    base_edits = {
        key: {
            k: v
            for k, v in p.items()
            if k not in _manual_keys(kinds[key])
            and not (key in color_specs and k in _COLOR_SCALE_PROPS)
        }
        for key, p in clean.items()
    }
    manual_edits = {
        key: {k: v for k, v in p.items() if k in _manual_keys(kinds[key])}
        for key, p in clean.items()
    }
    for key in sorted(base_edits, key=lambda k: (priority[kinds[k]], k)):
        kind, p = kinds[key], base_edits[key]
        if not p:
            continue
        if kind == "new":
            continue
        else:
            handler = "_edit_" + kind if kind is not None else "_edit_existing"
            roots.add(handler)
            selector, selector_roots = _selector(key)
            roots.update(selector_roots)
            body.append(f"    artist = {selector}")
            body.append(f"    {handler}(fig, artist, {p!r})")
            if use_legend_sync and kind in ("line", "scatter", "bar", "patch", None):
                body.append(f"    legend_changes.append((artist, {p!r}))")
            elif (
                use_legend_sync
                and kind == "colorbar"
                and any(prop in p for prop in ("cmap", "vmin", "vmax"))
            ):
                body.append(
                    f"    legend_changes.append((artist.mappable, { {k: v for k, v in p.items() if k in ('cmap', 'vmin', 'vmax')}!r}))"
                )
            if (
                use_mappables
                and kind in ("scatter", "image", "colorbar", None)
                and any(prop in p for prop in ("cmap", "vmin", "vmax"))
            ):
                body.append("    changed_mappables.append(getattr(artist, 'mappable', artist))")
            if kind == "legend" and "labels" in p:
                body.append("    overridden_legend_labels.append(artist)")
    if use_mappables:
        roots.add("_refresh_colorbars")
        body.append("    _refresh_colorbars(fig, changed_mappables)")
    if use_legend_sync:
        body.append("    _sync_legends(legend_sources, legend_changes, overridden_legend_labels)")
    fit_specs = {
        key: p
        for key, p in clean.items()
        if kinds[key] != "new" and any(k in p for k in ("xfit", "yfit", "zfit"))
    }
    if fit_specs:
        roots.add("_apply_fits")
        body.append(f"    _apply_fits(fig, {fit_specs!r})")
    new_specs = {key: p for key, p in clean.items() if kinds[key] == "new"}
    refresh_insets = any(
        node["kind"] == "inset" and node["id"] not in new_specs for node in (nodes or [])
    ) and (bool(color_specs) or any(kind != "new" and base_edits[k] for k, kind in kinds.items()))
    if new_specs or refresh_insets:
        roots.add("_new_overlays")
        body.append(f"    _new_overlays(fig, {new_specs!r}, {refresh_insets!r})")
    if any(manual_edits.values()):
        roots.add("_freeze_layout")
        body.append("    _freeze_layout(fig)")
        for key in sorted(manual_edits, key=lambda k: (priority[kinds[k]], k)):
            p, kind = manual_edits[key], kinds[key]
            if not p:
                continue
            selector, selector_roots = _selector(key)
            roots.update(selector_roots)
            handler = "_edit_" + kind if kind is not None else "_edit_existing"
            roots.add(handler)
            body.append(f"    artist = {selector}")
            body.append(f"    {handler}(fig, artist, {p!r})")
    for key, p in clean.items():
        if _CAMERA.intersection(p):
            selector, helpers = _selector(key)
            roots.update(helpers)
            roots.add("_set_camera")
            body.append(f"    _set_camera(fig, {selector}, {p!r})")
    axes_3d = {
        n["id"]
        for n in (nodes or [])
        if n.get("props", {}).get("native3D") or n.get("props", {}).get("surface")
    }
    spatial = {
        key: p
        for key, p in clean.items()
        if kinds[key] in ("axes", None)
        and _COORDINATE_LIMITS.intersection(p)
        and (not nodes or key in axes_3d or p.get("surface") or _SPATIAL_LIMITS.intersection(p))
    }
    if spatial:
        roots.add("_apply_spatial_limits")
        body.append(f"    _apply_spatial_limits(fig, {spatial!r})")
    body.append("    return fig")
    imports = textwrap.dedent("""\
        from functools import partial
        from urllib.parse import unquote
        import numpy as np
        from matplotlib.axes import Axes
        from matplotlib.axis import Axis
        from matplotlib.collections import Collection, PathCollection, QuadMesh
        from matplotlib.colorbar import Colorbar
        from matplotlib.colors import to_rgba, to_rgba_array, is_color_like
        from matplotlib.container import BarContainer, ErrorbarContainer
        from matplotlib.figure import Figure
        from matplotlib.image import AxesImage
        from matplotlib.legend import Legend
        from matplotlib.lines import Line2D
        from matplotlib.patches import Patch, FancyArrowPatch, Rectangle, Ellipse
        from matplotlib.offsetbox import DrawingArea, VPacker
        from matplotlib.text import Text, Annotation
        from matplotlib.transforms import Bbox, ScaledTranslation
        from matplotlib.ticker import AutoLocator, LogLocator, SymmetricalLogLocator, MultipleLocator, FixedLocator, StrMethodFormatter, AutoMinorLocator, NullLocator
    """)
    # A sparsely edited, previously exported overlay inherits its authored
    # properties at call time. Its defaults cannot be pruned using patch keys.
    partial_overlay = refresh_insets or any(key.startswith("new:") for key in clean)
    used_props = None if partial_overlay else set().union(*(set(p) for p in clean.values()))
    # Only self-contained overlays can be specialized. An inherited patch
    # may replay any kind of overlay, including children of an earlier inset.
    overlay_kinds = {spec.get("kind") for spec in new_specs.values()}
    if refresh_insets or "inset" in overlay_kinds or None in overlay_kinds:
        overlay_kinds = None
    if used_props and "tickfamily" in used_props:
        used_props.add("family")
    helper_source = _helper_source(sorted(roots), used_props, overlay_kinds)
    # Include only imports whose symbols occur in the selected helper subset.
    used = {
        node.id
        for node in ast.walk(
            ast.parse(helper_source + "\n\ndef _generated_body(fig):\n" + "\n".join(body))
        )
        if isinstance(node, ast.Name)
    }
    if any("Annotation" in line for line in body):
        used.add("Annotation")
    import_lines = []
    for node in ast.parse(imports).body:
        node.names = [alias for alias in node.names if (alias.asname or alias.name) in used]
        if node.names:
            import_lines.append(ast.unparse(node))
    # Keep implementation names local. Several independently copied figures
    # can otherwise overwrite each other's pruned helpers in one notebook.
    local = "\n".join(import_lines) + "\n\n" + helper_source
    return (
        "# Generated by PyFigEdit. Apply to any matching Matplotlib figure.\n"
        "def apply_pyfigedit(fig):\n"
        '    """Apply the saved presentation changes without altering plotted data."""\n'
        + textwrap.indent(local.strip(), "    ")
        + "\n\n"
        + "\n".join(body)
        + "\n"
    )
