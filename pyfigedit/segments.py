"""Bulk operations for large, ordinary two-point Matplotlib line segments."""

import hashlib
import math
import pickle
from collections import OrderedDict, UserList
from functools import cached_property

import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.path import Path


class SegmentPaths(UserList):
    """A private renderer copy. Materialize native, independently mutable paths on demand."""

    def __init__(self, block=(), template=None):
        if template is None:
            super().__init__(block)
            block = None
        # A pristine block has immutable backing storage, so its digest
        # remains valid until the first request for mutable Path objects.
        self.block = (
            np.frombuffer(block.tobytes(), dtype=block.dtype).reshape(block.shape)
            if block is not None
            else None
        )
        self.template = template

    def __len__(self):
        return len(self.block) if self.block is not None else len(self.data)

    @cached_property
    def data(self):
        paths = expand_segments(self.block.copy(), self.template)
        # Once a caller has seen the paths it can edit or replace any vertex.
        # Always inspect those live paths from now on.
        self.block = None
        return paths

    @cached_property
    def fingerprint(self):
        digest = hashlib.sha256()
        hash_segments(digest, self.block)
        return digest.hexdigest()


def expand_segments(block, template):
    return [Path._fast_from_codes_and_verts(row, None, template) for row in block]


def segment_array(obj):
    """Return an exact (n, 2, 2) block or defer to the general collection code."""
    if type(obj) is not LineCollection:
        return None
    paths = obj.get_paths()
    if len(paths) < 1024:
        return None
    if isinstance(paths, SegmentPaths) and paths.block is not None:
        return paths.block
    vertices = []
    for path in paths:
        if type(path) is not Path or path.codes is not None:
            return None
        v = path.vertices
        if type(v) is not np.ndarray or v.shape != (2, 2) or v.dtype != np.float64:
            return None
        vertices.append(v)
    return np.asarray(vertices)


def hash_segments(digest, block):
    """Hash exactly the same dtype, shape and bytes as the per-path loop."""
    header = repr((block.dtype.str, block.shape[1:])).encode("ascii")
    raw = block.view(np.uint8).reshape(len(block), -1)
    rows = np.empty((len(block), len(header) + raw.shape[1]), dtype=np.uint8)
    rows[:, : len(header)] = np.frombuffer(header, dtype=np.uint8)
    rows[:, len(header) :] = raw
    digest.update(rows)


def clip_region(clip, pixels):
    height, width = pixels.shape[:2]
    x0, y0, x1, y1 = clip.extents
    left, right = max(0, math.floor(x0) - 2), min(width, math.ceil(x1) + 2)
    top, bottom = (
        max(0, height - math.ceil(y1) - 2),
        min(height, height - math.floor(y0) + 2),
    )
    if right > left and bottom > top:
        return np.s_[top:bottom, left:right]
    return None


def _intersecting(block, transform, region, height, changed, pad):
    """Find all two-point strokes that can touch a changed background pixel."""
    xy = transform.transform(block.reshape(-1, 2)).reshape(-1, 2, 2)
    if not np.isfinite(xy).all():
        return None
    xy[:, :, 0] -= region[1].start
    xy[:, :, 1] = height - region[0].start - xy[:, :, 1]
    low = np.minimum(xy[:, 0], xy[:, 1]) - pad
    high = np.maximum(xy[:, 0], xy[:, 1]) + pad
    x0, y0 = np.clip(low, 0, changed.shape[::-1]).astype(np.intp).T
    x1, y1 = np.clip(np.ceil(high), 0, changed.shape[::-1]).astype(np.intp).T
    # The summed-area table answers all rectangle queries in one index pass.
    sums = np.zeros((changed.shape[0] + 1, changed.shape[1] + 1), dtype=np.int32)
    view = sums[1:, 1:]
    np.cumsum(changed, axis=1, dtype=np.int32, out=view)
    np.cumsum(view, axis=0, out=view)
    return sums[y1, x1] - sums[y1, x0] - sums[y0, x1] + sums[y0, x0] > 0


class SegmentCache:
    """Reuse exact Agg pixels of dense strokes on unchanged backgrounds.

    Cache the renderer call, not a whole Axes. Overlapping panels, changed
    limits, alpha, clipping and draw order all affect the cache key. Export
    and the user's own canvas never install this hook.
    """

    limit = 32 * 1024**2

    def __init__(self):
        self.tiles = OrderedDict()
        self.size = 0

    def draw(self, canvas):
        renderer = canvas.get_renderer()
        draw = renderer.draw_path_collection

        def collection(
            gc, transform, paths, transforms, offsets, offset_transform, *style, **kw
        ):
            def paint(parts):
                return draw(
                    gc,
                    transform,
                    parts,
                    transforms,
                    offsets,
                    offset_transform,
                    *style,
                    **kw,
                )

            if not isinstance(paths, SegmentPaths) or paths.block is None:
                return paint(paths)
            clip = gc.get_clip_rectangle()
            if (
                clip is None
                or gc.get_clip_path()[0] is not None
                or gc.get_hatch()
                or gc.get_sketch_params()
                or not np.isfinite(clip.extents).all()
            ):
                return paint(paths.data)
            pixels = np.asarray(renderer.buffer_rgba())
            height, width = pixels.shape[:2]
            region = clip_region(clip, pixels)
            if region is None or pixels[region].nbytes > self.limit // 2:
                return paint(paths.data)
            tile = pixels[region]
            args = (
                width,
                height,
                renderer.dpi,
                clip.extents,
                gc.get_snap(),
                gc.get_capstyle(),
                gc.get_joinstyle(),
                gc.get_alpha(),
                gc.get_forced_alpha(),
                transform.get_matrix(),
                transforms,
                offsets,
                offset_transform.get_matrix(),
                style,
                kw,
                paths.template,
            )
            try:
                key = hashlib.sha256(pickle.dumps(args, protocol=5))
            except (TypeError, AttributeError, pickle.PickleError):
                return paint(paths.data)
            key.update(paths.block)
            key = key.digest()
            saved = self.tiles.pop(key, None)
            if saved:
                before, after = saved
                self.size -= 2 * before.nbytes
                if np.array_equal(tile, before):
                    tile[:] = after
                    self.tiles[key] = saved
                    self.size += 2 * before.nbytes
                    return
                # Repaint crossing strokes in native order and with the
                # original per-segment colors. Restore all unaffected pixels
                # from the previous draw, without blending anything twice.
                if (
                    not len(transforms)
                    and offsets.shape == (1, 2)
                    and not np.any(offset_transform.transform(offsets))
                    and len(style) == 7
                    and not len(style[0])
                    and len(style[1]) in (1, len(paths))
                    and all(len(s) == 1 for s in style[2:6])
                    and np.isfinite(style[2][0])
                ):
                    changed = (tile.view(np.uint32) != before.view(np.uint32))[:, :, 0]
                    keep = _intersecting(
                        paths.block,
                        transform,
                        region,
                        height,
                        changed,
                        3 + abs(float(style[2][0])) * renderer.dpi / 72,
                    )
                    if keep is not None:
                        before[:] = tile
                        if keep.any():
                            if len(style[1]) > 1:
                                style = (style[0], style[1][keep], *style[2:])
                            if isinstance(kw.get("hatchcolors"), np.ndarray) and len(
                                kw["hatchcolors"]
                            ) == len(paths):
                                kw["hatchcolors"] = kw["hatchcolors"][keep]
                            paint(expand_segments(paths.block[keep], paths.template))
                        np.copyto(tile, after, where=~changed[:, :, None])
                        after[:] = tile
                        self.tiles[key] = saved
                        self.size += 2 * before.nbytes
                        return
            # Agg reads these paths synchronously. Discard the temporary
            # objects, leaving the compact array for verification and bounds.
            before = tile.copy()
            paint(expand_segments(paths.block, paths.template))
            while self.size + 2 * tile.nbytes > self.limit:
                self.size -= 2 * self.tiles.popitem(last=False)[1][0].nbytes
            self.tiles[key] = before, tile.copy()
            self.size += 2 * tile.nbytes

        renderer.draw_path_collection = collection
        try:
            canvas.draw()
        finally:
            renderer.draw_path_collection = draw
