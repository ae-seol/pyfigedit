"""Batch adjacent identical marker strokes for private Agg previews only."""

from contextlib import ExitStack, contextmanager
from copy import copy
from itertools import groupby

import numpy as np
from matplotlib.axes import Axes
from matplotlib.lines import Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.transforms import (
    Affine2D,
    Bbox,
    BboxTransformTo,
    CompositeGenericTransform,
    TransformedBbox,
)


def compact_worker_lines(fig):
    """Share identical standard glyphs and axes clips in a worker-owned graph.

    A clip with the same pixel bounds today need not follow an axes tomorrow.
    Require Matplotlib's complete unit-rectangle transform, including the
    identity patch rotation. Custom transforms and masks stay independent.
    """
    unit = Bbox.unit().get_points()
    identity = np.eye(3)
    glyphs = {}
    for ax in fig.axes:
        if type(ax) is not Axes or len(ax.lines) < 128:
            continue
        clip = None
        checked = None
        for line in ax.lines:
            if type(line) is not Line2D:
                continue
            box = line.get_clip_box()
            if type(box) is TransformedBbox and box is not checked:
                t = box._transform
                if (
                    type(t) is CompositeGenericTransform
                    and t._b is ax.transAxes
                    and type(t._a) is CompositeGenericTransform
                    and type(t._a._a) is BboxTransformTo
                    and type(t._a._b) is Affine2D
                    and type(t._a._a._boxout) is Bbox
                    and type(box._bbox) is Bbox
                    and np.array_equal(t._a._a._boxout.get_points(), unit)
                    and np.array_equal(t._a._b.get_matrix(), identity)
                    and np.array_equal(box._bbox.get_points(), unit)
                ):
                    if clip is None:
                        clip = box
                    else:
                        line.clipbox = clip
                    checked = clip
            marker = line._marker
            if (
                type(marker) is MarkerStyle
                and isinstance(line.get_marker(), str)
                and marker.get_user_transform() is None
            ):
                key = (
                    line.get_marker(),
                    marker.get_fillstyle(),
                    marker.get_joinstyle(),
                    marker.get_capstyle(),
                )
                line._marker = glyphs.setdefault(key, marker)


def _style(line):
    if (
        type(line) is not Line2D
        or line.axes is None
        or line.get_linestyle() != "None"
        or line.get_transform() is not line.axes.transData
        or line.get_markevery() is not None
        or line.get_drawstyle() != "default"
        or not line.get_visible()
        or line.get_animated()
        or line.get_rasterized()
        or not line.get_clip_on()
        or line.get_clip_box() is None
        or line.get_clip_path() is not None
        or line.get_path_effects()
        or line.get_agg_filter()
        or line.get_sketch_params()
        or "draw" in vars(line)
        or line.get_fillstyle() != "full"
        or line._marker.get_user_transform() is not None
        or not isinstance(line.get_marker(), str)
        or line.get_marker() not in (".", "o", "s")
        or not 0 < len(line.get_xydata()) <= 64
    ):
        return None
    # Include the raw "auto" value because it also affects edge alpha.
    colors = line.get_color(), line._markeredgecolor, line.get_markerfacecolor()
    if not all(
        isinstance(c, str)
        or (type(c) is tuple and all(isinstance(v, (float, int)) for v in c))
        for c in colors
    ):
        return None
    return (
        line.get_zorder(),
        line.get_alpha(),
        line.get_markersize(),
        line.get_markeredgewidth(),
        line.get_marker(),
        line._marker.get_capstyle(),
        line._marker.get_joinstyle(),
        line.get_antialiased(),
        colors,
        tuple(line.get_clip_box().extents),
    )


def _batch(items):
    children = []
    for key, group in groupby(items, _style):
        if key is None:
            children.extend(group)
            continue
        lines = list(group)
        if len(lines) < 8:
            children.extend(lines)
            continue
        # Stay below Matplotlib's long-trajectory x subslicing threshold.
        pos = 0
        while pos < len(lines):
            parts = []
            size = 0
            while pos < len(lines) and size < 850:
                data = lines[pos].get_xydata()
                parts.append(data)
                size += len(data)
                pos += 1
            proxy = copy(lines[pos - 1])
            proxy.set_data(*np.concatenate(parts).T)
            children.append(proxy)
    return children


class MarkerBlocks:
    """Cache display paths in source order, with independent invalidation by line."""

    def __init__(self, items):
        self.items = items
        self.blocks = {}
        self.slots = {
            line: i // 64 for i, line in enumerate(items) if type(line) is Line2D
        }

    def invalidate(self, line):
        self.blocks.pop(self.slots.get(line), None)

    def draw_list(self):
        result = []
        for i in range(0, len(self.items), 64):
            slot = i // 64
            if slot not in self.blocks:
                self.blocks[slot] = _batch(self.items[i : i + 64])
            result.extend(self.blocks[slot])
        return result


@contextmanager
def marker_batches(ax, cache=None):
    """Keep the artist tree intact. Only Axes.draw sees the temporary paths."""
    if (
        type(ax) is not Axes
        or not ax.get_visible()
        or len(ax._children) < 64
        or "get_children" in vars(ax)
        or ax.get_legend() is not None
        or ax.child_axes
        or ax.get_agg_filter()
        or ax.get_xscale() not in ("linear", "log")
        or ax.get_yscale() not in ("linear", "log")
        or ax.xaxis.get_units() is not None
        or ax.yaxis.get_units() is not None
    ):
        yield
        return
    items = ax.get_children()
    if cache is not None and len(items) >= 512:
        previous = cache.get(ax)
        if previous is None or previous.items != items:
            cache[ax] = previous = MarkerBlocks(items)
        children = previous.draw_list()
    else:
        children = _batch(items)
    if len(children) == len(items):
        yield
        return
    ax.get_children = lambda: children.copy()
    try:
        yield
    finally:
        del ax.get_children


@contextmanager
def figure_markers(fig, cache=None):
    """Only batch fixed views with no draw callbacks. Never used for export."""
    with ExitStack() as stack:
        if (
            fig.get_layout_engine() is None
            and not fig.legends
            and not fig.canvas.callbacks.callbacks.get("draw_event")
        ):
            for ax in fig.axes:
                stack.enter_context(marker_batches(ax, cache))
        yield
