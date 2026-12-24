"""Temporary high-resolution crops for fixed, native 2D grids."""

import os
import struct
import zlib
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from matplotlib.axes import Axes
from matplotlib.axis import Axis
from matplotlib.collections import Collection
from matplotlib.image import AxesImage, BboxImage, FigureImage
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, Patch
from matplotlib.quiver import Barbs, Quiver
from matplotlib.table import Table
from matplotlib.text import Text

_THREADS = min(4, os.cpu_count() or 1)


def family(axes):
    found = list(axes)
    for ax in found:
        found.extend(ax.child_axes)
    return found


def reusable_grid(fig):
    """Exclude projections, layout callbacks and custom draw methods."""
    if fig.canvas.callbacks.callbacks.get("draw_event"):
        return False
    axes = family(fig.axes)
    for ax in axes:
        locator = ax.get_axes_locator()
        if type(ax) is not Axes or "draw" in vars(ax):
            return False
        if locator is not None and not type(locator).__module__.startswith(
            "matplotlib."
        ):
            return False
        for item in ax.get_children():
            # A table remembers how far its fonts had to shrink. Quivers
            # specified in dots retain their first screen-space arrow size.
            if isinstance(item, Table) or (
                isinstance(item, Quiver) and "dots" in (item.units, item.scale_units)
            ):
                return False
            if (
                "draw" in vars(item)
                or not type(item).__module__.startswith("matplotlib.")
                or item.get_agg_filter()
            ):
                return False
    return True


def _keeps_pixels(item):
    if isinstance(item, Line2D):
        return False
    if isinstance(item, Collection):
        return isinstance(item, (Quiver, Barbs)) or len(item.get_transforms()) > 0
    if type(item) is Text:
        return item.get_bbox_patch() is not None
    return isinstance(item, FancyArrowPatch) or not isinstance(
        item, (Patch, Axis, Axes, AxesImage, BboxImage, FigureImage)
    )


def settle(fig, drawn, renderer):
    """Restore display geometry without painting over the last committed frame."""
    for ax in family(fig.axes):
        locator = ax.get_axes_locator()
        ax.apply_aspect(locator(ax, renderer) if locator else None)
    with renderer._draw_disabled():
        for owner in (fig, *family(drawn)):
            for item in owner.get_children():
                if item.get_visible() and _keeps_pixels(item):
                    item.draw(renderer)


def _chunk(kind, data):
    crc = zlib.crc32(data, zlib.crc32(kind))
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


def png_bytes(pixels, cache=None):
    """Encode lossless RGBA. Cache independent strips on a fixed-size screen."""
    height, width = pixels.shape[:2]
    rows = pixels.reshape(height, width * 4)
    step = 32 if cache is not None else 64

    def encode(start):
        part = rows[start : start + step]
        raw = np.empty((len(part), 1 + width * 4), dtype=np.uint8)
        if cache is not None:
            # Filter None keeps every cached strip independent of its neighbours.
            raw[:, 0] = 0
            raw[:, 1:] = part
        else:
            # Filter Up for one-off crops. The preceding scanline is available.
            raw[:, 0] = 2
            raw[0, 1:] = part[0] - rows[start - 1] if start else part[0]
            np.subtract(part[1:], part[:-1], out=raw[1:, 1:])
        encoder = zlib.compressobj(1, wbits=-15)
        block = encoder.compress(raw) + encoder.flush(zlib.Z_SYNC_FLUSH)
        return (
            part.copy() if cache is not None else None,
            zlib.adler32(raw),
            raw.size,
            _chunk(b"IDAT", block),
        )

    strips = {} if cache is None else cache
    starts = range(0, height, step)
    changed = [
        s
        for s in starts
        if s not in strips or not np.array_equal(strips[s][0], rows[s : s + step])
    ]
    if len(changed) * step * width * 4 > (1 << 20) and _THREADS > 1:
        with ThreadPoolExecutor(_THREADS) as pool:
            strips.update(zip(changed, pool.map(encode, changed), strict=True))
    else:
        strips.update((s, encode(s)) for s in changed)
    parts = [
        b"\x89PNG\r\n\x1a\n",
        _chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 6, 0, 0, 0)),
        _chunk(b"IDAT", b"\x78\x01"),
    ]
    low, high = 1, 0
    for start in starts:
        _, check, size, block = strips[start]
        # Combine Adler checksums in scanline order, including cached strips.
        high = (high + (check >> 16) + size * (low - 1)) % 65521
        low = (low + (check & 0xFFFF) - 1) % 65521
        parts.append(block)
    parts.append(_chunk(b"IDAT", b"\x03\x00" + struct.pack(">I", high << 16 | low)))
    parts.append(_chunk(b"IEND", b""))
    return b"".join(parts)
