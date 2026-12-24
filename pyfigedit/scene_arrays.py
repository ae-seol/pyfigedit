"""Batch short marker geometry without merging the editable series.

A block is private to one render. Work in display coordinates, then copy out
independent standard scene nodes. Nothing stored in a project depends on this
representation.
"""

import math

import numpy as np
from matplotlib.axes import Axes

from .markers import _style


class MarkerNode(dict):
    """A node containing only finite Python scalars and JSON-ready geometry."""


def marker_nodes(fig, records, only, errors):
    """Vectorize homogeneous points, keeping order, clipping and every ID."""
    if len(records) < 256:
        return {}
    from .artists import _box, _output_hints, _props

    result = {}
    w, h = fig.bbox.width, fig.bbox.height

    def flush(lines):
        if len(lines) < 24:
            return
        first = lines[0][2]
        props = _props(fig, "line", first)
        props["label"] = ""
        model = {"kind": "line", "props": props, "move": None, "resize": False}
        _output_hints("line", first, model)
        if not all(
            value is None
            or type(value) in (int, bool, str)
            or (type(value) is float and math.isfinite(value))
            for value in props.values()
        ):
            return
        data = np.stack([row[2].get_xydata() for row in lines])
        originals = np.stack([row[2].get_path().vertices for row in lines])
        supported = (data == originals).all(axis=(1, 2))
        if not supported.any():
            return
        display = first.axes.transData.transform(data.reshape(-1, 2)).reshape(
            data.shape
        )
        supported &= np.isfinite(display).all(axis=(1, 2))
        if not supported.all():
            # A single gap or custom path must not disable batching for its
            # neighbours. Recompute only the exceptional rows individually.
            lines = [row for row, ok in zip(lines, supported) if ok]
            if not lines:
                return
            display = display[supported]
        # Use exactly the same padding as Line2D.get_window_extent and
        # artists._paths. The box covers the whole line, including clipped points.
        radius = first.get_markersize() / 72.0 * fig.dpi * 0.5
        lo = display.min(axis=1) - radius
        hi = display.max(axis=1) + radius
        span = hi - lo
        bounds = np.column_stack(
            (lo[:, 0] / w, 1 - hi[:, 1] / h, span[:, 0] / w, span[:, 1] / h)
        )
        if not np.isfinite(bounds).all():
            return
        clip = first.get_clip_box()
        pad = max(first.get_linewidth(), first.get_markersize()) * fig.dpi / 144 + 1
        x0, y0, x1, y1 = clip.extents + [-pad, -pad, pad, pad]
        x, y = display[..., 0], display[..., 1]
        inside = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
        x /= w
        y[:] = 1 - y / h
        if inside.all():
            paths = display[:, :, None, :].tolist()
        else:
            paths = [
                part[mask, None, :].tolist() for part, mask in zip(display, inside)
            ]
        box = _box(fig, clip)
        for row, extent, points in zip(lines, bounds.tolist(), paths):
            key, _, line, parent, name = row
            label = line.get_label()
            if not isinstance(label, str):
                continue
            result[key] = MarkerNode(
                model,
                id=key,
                parent=parent,
                name=str(name),
                box=extent,
                paths=points,
                clipBox=box.copy(),
                props={**props, "label": "" if label.startswith("_") else label},
            )

    blocks = {}
    for row in records:
        key, kind, artist, _, _ = row
        if (
            kind != "line"
            or (only is not None and key not in only)
            or id(artist) in errors
        ):
            continue
        ax = artist.axes
        if (
            type(ax) is not Axes
            or ax.get_xscale() not in ("linear", "log")
            or ax.get_yscale() not in ("linear", "log")
            or "get_window_extent" in vars(artist)
        ):
            continue
        style = _style(artist)
        if (
            style is None
            or artist.get_path().codes is not None
            or artist.get_path().vertices.shape != artist.get_xydata().shape
        ):
            continue
        signature = ax, style, artist.get_linewidth(), len(artist.get_xydata())
        # A plot with distinct colors for every point is cheaper on the
        # ordinary path than retaining thousands of one-element buckets.
        if len(blocks) >= 128 and signature not in blocks:
            continue
        block = blocks.setdefault(signature, [])
        block.append(row)
        if len(block) == 512:
            flush(block)
            block.clear()
    for block in blocks.values():
        flush(block)
    return result
