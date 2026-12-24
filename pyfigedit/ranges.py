"""Read-only data-space gestures evaluated on the actual committed Agg axes."""

from __future__ import annotations

import math
from datetime import datetime

import numpy as np
from matplotlib import dates as mdates
from matplotlib.axes import Axes
from matplotlib.collections import PathCollection

from .artists import artist_map
from .range_math import (
    _format_value,
    _sample_at_x,
    _visible_markers,
    _visible_scatter,
    _visible_stroke,
)


def range_info(ax):
    """Compact axis descriptors for the statusbar. Edits use transData on the worker."""
    ax = getattr(ax, "_pfe_surface_axes", ax)
    info = {"projection": ax.name}
    for dim in "xyz" if ax.name == "3d" else "xy":
        axis = getattr(ax, dim + "axis")
        scale = axis.get_scale()
        converter = axis.get_converter()
        start, end = axis.get_view_interval()
        description = dict(
            scale=scale, min=float(start), max=float(end), label=axis.label.get_text()
        )
        if scale == "symlog":
            transform = axis.get_transform()
            description.update(
                base=transform.base, linthresh=transform.linthresh, linscale=transform.linscale
            )
        if scale == "asinh":
            description["linearWidth"] = float(axis.get_transform().linear_width)
        if converter is not None:
            module = type(converter).__module__
            if module.startswith("matplotlib.dates") or "date" in type(converter).__name__.lower():
                description.update(unit="date", epoch=float(mdates.date2num(datetime(1970, 1, 1))))
            elif module.startswith("matplotlib.category"):
                description["unit"] = "category"
        info[dim] = description
    return info


def _pair(value):
    if (
        not isinstance(value, (list, tuple))
        or len(value) != 2
        or any(type(n) not in (float, int) or not math.isfinite(n) or abs(n) > 100 for n in value)
    ):
        raise ValueError("Check canvas coordinates.")
    return np.asarray(value, dtype=float)


def _coordinate(ax, point):
    with np.errstate(all="ignore"):
        values = ax.transData.inverted().transform(point)
    for dim, value in zip("xy", values):
        scale = getattr(ax, dim + "axis").get_scale()
        if (
            not np.isfinite(value)
            or (scale == "log" and value <= 0)
            or (scale == "logit" and not 0 < value < 1)
        ):
            raise ValueError(
                "Cannot convert this point to data coordinates. Check scale and limits."
            )
    return np.asarray(values, dtype=float)


def _nearest(ax, pointer, *, allow_empty=False):
    """Search the underlying samples, never the reduced browser hit paths."""
    nearest = None
    distance = math.inf
    box = ax.bbox
    for artist in [*ax.lines, *ax.collections]:
        if not artist.get_visible() or (
            (hasattr(artist, "_pfe_overlay_owner") or hasattr(artist, "_pfe_new_props"))
            and not getattr(artist, "_pfe_inset_copy", False)
        ):
            continue
        alpha = artist.get_alpha()
        if alpha is not None and not np.any(np.asarray(alpha) > 0):
            continue
        if isinstance(artist, PathCollection) and artist.get_offset_transform() is ax.transData:
            samples = _visible_scatter(artist)
        elif hasattr(artist, "get_xydata") and artist.get_transform() is ax.transData:
            samples = artist.get_xydata() if _visible_stroke(artist) else _visible_markers(artist)
        else:
            continue
        for start in range(0, len(samples), 100000):
            xy = np.ma.asarray(samples[start : start + 100000], dtype=float).filled(np.nan)
            with np.errstate(all="ignore"):
                px = ax.transData.transform(xy)
            valid = (
                np.isfinite(xy).all(axis=1)
                & np.isfinite(px).all(axis=1)
                & (px[:, 0] >= box.x0 - 1e-6)
                & (px[:, 0] <= box.x1 + 1e-6)
                & (px[:, 1] >= box.y0 - 1e-6)
                & (px[:, 1] <= box.y1 + 1e-6)
            )
            if not valid.any():
                continue
            diffs = px[valid] - pointer
            distances = np.einsum("ij,ij->i", diffs, diffs)
            i = distances.argmin()
            if distances[i] < distance:
                distance = distances[i]
                nearest = xy[valid][i]
                source = artist
    if nearest is None:
        if allow_empty:
            return None
        raise ValueError("No visible line or scatter sample to attach.")
    return nearest, source


def _move_guide(ax, objects, operation, delta):
    key = operation.get("id")
    obj = objects.get(key) if isinstance(key, str) else None
    spec = getattr(obj, "_pfe_new_props", {})
    kind = spec.get("kind")
    if kind not in ("vline", "hline", "vspan", "hspan") or obj.axes is not ax:
        raise ValueError("Check the selected guide or band.")
    i = 0 if kind.startswith("v") else 1
    changed = {}
    for name in ("value",) if kind.endswith("line") else ("start", "end"):
        coord = _coordinate(ax, np.array(ax.bbox.get_points()).mean(axis=0))
        coord[i] = spec[name]
        points = ax.transData.transform(coord)
        points[i] += delta[i]
        changed[name] = float(_coordinate(ax, points)[i])
    return {"patch": {key: changed}}


def _nice(value):
    magnitude = 10 ** math.floor(math.log10(value))
    return next(magnitude * n for n in (5, 2, 1) if magnitude * n <= value * (1 + 1e-12))


def _bounds(ax, start, end, dimensions):
    left, bottom = np.minimum(start, end)
    right, top = np.maximum(start, end)
    first = _coordinate(ax, (left, bottom))
    last = _coordinate(ax, (right, top))
    result = {}
    for dim in dimensions:
        i = "xy".index(dim)
        if first[i] == last[i] or abs(start[i] - end[i]) < 1e-7:
            raise ValueError("Use different endpoints.")
        # xmin is the LEFT end, ymin is the BOTTOM end. Inverted axes stay inverted.
        result[dim + "min"] = float(first[i])
        result[dim + "max"] = float(last[i])
    return result


def _inset_position(ax, start, end, width=0.37, height=0.34):
    """Rank corner placements using committed pixels. No new plot is drawn.

    Prefer free space away from the source box, text and legends. A bounded
    sample estimates trace density only for placement, never for measurements.
    Coordinates returned here are relative to the parent and increase downward.
    """
    first, last = ax.bbox.get_points()
    extent = last - first
    roi = (np.array([np.minimum(start, end), np.maximum(start, end)]) - first) / extent
    targets = [
        item
        for item in [ax.get_legend(), *ax.texts, *ax.child_axes, *ax.artists]
        if item is not None and item.get_visible()
    ]
    boxes = []
    renderer = ax.figure.canvas.get_renderer()
    for artist in targets:
        try:
            rect = (artist.get_window_extent(renderer).get_points() - first) / extent
        except (AttributeError, TypeError, ValueError, OverflowError):
            continue
        if np.isfinite(rect).all() and np.all(rect[1] > rect[0]):
            boxes.append(rect)

    traces = []
    for artist in [*ax.lines, *ax.collections]:
        if len(traces) >= 48:
            break
        if not artist.get_visible() or hasattr(artist, "_pfe_new_props"):
            continue
        if hasattr(artist, "get_xydata") and artist.get_transform() is ax.transData:
            data = artist.get_xydata()
        elif isinstance(artist, PathCollection) and artist.get_offset_transform() is ax.transData:
            data = artist.get_offsets()
        else:
            continue
        values = np.ma.asarray(data[:: max(1, (len(data) + 511) // 512)], dtype=float).filled(
            np.nan
        )
        if len(values):
            with np.errstate(all="ignore"):
                xy = (ax.transData.transform(values) - first) / extent
            visible = np.isfinite(xy).all(axis=1) & (xy >= 0).all(axis=1) & (xy <= 1).all(axis=1)
            if np.any(visible):
                traces.append(xy[visible])
    points = np.concatenate(traces) if traces else np.empty((0, 2))

    def score(position):
        x, y = position
        lo = np.array([x, 1 - y - height])
        hi = lo + [width, height]

        def cost(rect, padding):
            overlap = np.minimum(hi + padding, rect[1]) - np.maximum(lo - padding, rect[0])
            if not np.all(overlap > 0):
                return 0.0
            area = np.prod(rect[1] - rect[0])
            return 0.1 + np.prod(overlap) / max(1e-12, min(area, width * height))

        center = (lo + hi) * 0.5
        trace = ((points >= lo - 0.012) & (points <= hi + 0.012)).all(axis=1).sum() / max(
            1, len(points)
        )
        return (
            12 * cost(roi, 0.024)
            + 8 * sum(cost(b, 0.02) for b in boxes)
            + 2 * trace
            - 0.1 * np.linalg.norm(center - roi.mean(axis=0))
        )

    candidates = [(x, y) for x in (1 - width - 0.07, 0.065) for y in (0.07, 1 - height - 0.08)]
    return min(candidates, key=score)


def proposal(fig, operation):
    """Propose an edit without mutating the currently displayed plot."""
    if not isinstance(operation, dict) or not isinstance(operation.get("panel"), str):
        raise ValueError("Select a panel first.")
    objects = artist_map(fig)
    panel, tool = operation["panel"], operation.get("tool")
    ax = objects.get(panel)
    if not isinstance(ax, Axes) or hasattr(ax, "_colorbar") or not ax.get_visible():
        raise ValueError("Start inside a visible panel.")
    if ax.name != "rectilinear":
        raise ValueError("Requires a 2D Cartesian plot.")
    box = ax.bbox
    if min(box.width, box.height) <= 0:
        raise ValueError("Panel unavailable.")

    def screen(coords):
        x, y = _pair(coords)
        return fig.transFigure.transform((x, 1 - y))

    first, last = box.get_points()
    start = screen(operation.get("start"))
    end = screen(operation.get("end", operation["start"]))
    if tool == "dataMove":
        return _move_guide(ax, objects, operation, end - start)
    if np.any(start < first - 1.5) or np.any(start > last + 1.5):
        raise ValueError("Start inside a selected panel.")
    if tool == "rangePan":
        delta = end - start
        dims = "".join(dim for dim, offset in zip("xy", delta) if abs(offset) > 1e-7)
        return (
            {"patch": {panel: _bounds(ax, first - delta, last - delta, dims)}}
            if dims
            else {"patch": {}}
        )
    start = np.clip(start, first, last)
    end = np.clip(end, first, last)
    if tool == "insetROI":
        key = operation.get("id")
        child = objects.get(key) if isinstance(key, str) else None
        if (
            not isinstance(child, Axes)
            or getattr(child, "_pfe_inset_parent", None) is not ax
            or not child.get_visible()
            or not getattr(child, "_pfe_new_props", {}).get("showBox", True)
        ):
            raise ValueError("Select an inset linked to the source panel.")
        bounds = _bounds(ax, start, end, "xy")
        for dim in "xy":
            lower, upper = dim + "min", dim + "max"
            if (
                getattr(child, dim + "axis").get_inverted()
                != getattr(ax, dim + "axis").get_inverted()
            ):
                bounds[lower], bounds[upper] = bounds[upper], bounds[lower]
        return {"patch": {key: bounds}}
    if tool == "rangeWheel":
        factor = operation.get("factor")
        dims = operation.get("dims", "xy")
        if (
            type(factor) not in (float, int)
            or not 0.1 <= factor <= 10
            or dims not in ("x", "y", "xy")
        ):
            raise ValueError("Check the zoom factor.")
        return {
            "patch": {
                panel: _bounds(
                    ax, start + (first - start) * factor, start + (last - start) * factor, dims
                )
            }
        }
    if tool in ("rangeX", "rangeY", "rangeXY"):
        return {"patch": {panel: _bounds(ax, start, end, tool[5:].lower())}}
    if tool not in ("vline", "hline", "vspan", "hspan", "pointlabel", "scalebar", "inset"):
        raise ValueError("Unknown axis operation.")
    x, y = _coordinate(ax, start)
    u, v = (start - first) / (last - first)
    spec = {"kind": tool, "panel": panel, "visible": True, "zorder": 8}
    if tool in ("vline", "hline"):
        spec.update(
            value=x if tool == "vline" else y,
            color="#374558",
            linewidth=1.0,
            linestyle="--",
            alpha=0.9,
            zorder=2.5,
        )
    elif tool in ("vspan", "hspan"):
        i = 0 if tool == "vspan" else 1
        low, high = sorted((_coordinate(ax, start)[i], _coordinate(ax, end)[i]))
        if not high > low:
            raise ValueError("Drag a range to highlight.")
        spec.update(
            start=low,
            end=high,
            facecolor="#4477AA",
            edgecolor="none",
            linewidth=0,
            linestyle="-",
            alpha=0.18,
            zorder=0.8,
        )
    elif tool == "pointlabel":
        if operation.get("snapSample") is True:
            preview = operation.get("previewSample") is True
            match = _nearest(ax, start, allow_empty=preview)
            if match is None:
                return {"sample": None}
            (x, y), artist = match
            if preview:
                # The canvas uses figure fractions with its origin at the top left.
                sx, sy = fig.transFigure.inverted().transform(ax.transData.transform((x, y)))
                label = artist.get_label()
                return {"sample": {
                    "point": [float(sx), float(1 - sy)],
                    "text": f"({_format_value(ax.xaxis, x)}, {_format_value(ax.yaxis, y)})",
                    "label": label[:48] if isinstance(label, str) and not label.startswith("_") else "",
                }}
            kind = "scatter" if isinstance(artist, PathCollection) else "line"
            for by, value in (("gid", artist.get_gid()), ("label", artist.get_label())):
                if not isinstance(value, str) or not value or len(value) > 256:
                    continue
                ref = kind + ":" + by + ":" + value
                try:
                    if _sample_at_x(ax, ref, x) == y:
                        spec.update(sampleSource=ref, followSample=False)
                        break
                except ValueError:
                    continue
        spec["autoText"] = True
        text = f"({_format_value(ax.xaxis, x)}, {_format_value(ax.yaxis, y)})"
        font = ax.xaxis.label.get_fontproperties()
        spec.update(
            dataX=x,
            dataY=y,
            dx=-0.044 if u > 0.56 else 0.044,
            dy=0.076 if v > 0.7 else -0.076,
            size=max(6, 0.9 * font.get_size_in_points()),
            text=text,
            color="#182536",
            arrow=True,
            family=font.get_family()[0],
            ha="right" if u > 0.56 else "left",
            va="top" if v > 0.7 else "bottom",
            alpha=1,
            weight="normal",
            style="normal",
            rotation=0,
        )
    elif tool == "scalebar":
        info = range_info(ax)
        orient = next(
            (d for d in "xy" if info[d]["scale"] == "linear" and "unit" not in info[d]), None
        )
        if orient is None:
            raise ValueError("Scale bars require linear numeric axes.")
        size = _nice(abs(info[orient]["max"] - info[orient]["min"]) / 4)
        spec.update(
            length=size,
            orientation=orient,
            text="",
            showLabel=True,
            color="#172332",
            linewidth=2.2,
            size=9,
            family=ax.xaxis.label.get_family()[0],
            weight="normal",
            alpha=1,
            dx=0,
            dy=0,
            x=min(0.72 if orient == "x" else 0.95, u),
            y=min(0.91 if orient == "x" else 0.70, 1 - v),
        )
    else:
        x, y = _inset_position(ax, start, end)
        spec.update(_bounds(ax, start, end, "xy"))
        spec.update(
            x=x,
            y=y,
            w=0.37,
            h=0.34,
            showBox=True,
            connectors=True,
            ticks=True,
            size=7,
            color="#374558",
            linewidth=0.85,
            facecolor="#FFFFFF",
            zorder=12,
        )
    return {"create": spec}
