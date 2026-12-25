"""Bounded, camera-independent plotting geometry for interactive 3D previews.

Only the last committed Matplotlib drawing is sampled. No arrays from this
module enter printed figures, data verification, Python capture or project saves.
"""

from __future__ import annotations

import base64
import math

import numpy as np
from matplotlib.colors import to_rgba, to_rgba_array
from matplotlib.contour import ContourSet
from matplotlib.path import Path
from mpl_toolkits.mplot3d.art3d import (
    Line3D,
    Line3DCollection,
    Path3DCollection,
    Poly3DCollection,
)

from .spatial_clip import _box_positions as _positions
from .spatial_clip import (
    _clip_contour_path,
    _clip_faces_box,
    _clip_line_path,
)

# Divide the budget among visible artists. Large regular surfaces get a
# coarser grid of complete cells instead of losing individual triangles.
MAX_VERTICES = 112_000
MAX_POINTS = 32_000
MAX_ARTISTS = 128
CAMERA_KEYS = {"elevation", "azimuth", "roll", "projection", "zAspect"}


def pick(fig, panel, point, scale):
    """Hit-test the full projected artists from the last committed Agg frame."""
    from matplotlib.backend_bases import MouseEvent
    from matplotlib.collections import PathCollection

    from .artists import _index_records

    if (
        not isinstance(panel, str)
        or not all(
            isinstance(pair, list)
            and len(pair) == 2
            and all(type(v) in (float, int) and math.isfinite(v) for v in pair)
            for pair in (point, scale)
        )
        or not (0 < min(scale) <= max(scale) <= 1e6)
    ):
        raise ValueError("Choose a point on the current 3D axes.")
    ratio = np.array(scale) / fig.bbox.size
    pixel = np.array([point[0], 1 - point[1]]) * fig.bbox.size

    def distance(xy, dots=False):
        xy = (np.asarray(xy) - pixel) * ratio
        if not xy.size:
            return math.inf
        if dots or len(xy) == 1:
            delta = xy.reshape(-1, 2)
        else:
            if xy.ndim == 3:
                a, b = xy[:, 0], xy[:, 1]
            else:
                a, b = xy[:-1], xy[1:]
            d = b - a
            norm = np.einsum("ij,ij->i", d, d)
            t = np.clip(-np.einsum("ij,ij->i", a, d) / np.maximum(norm, 1e-30), 0, 1)
            delta = a + t[:, None] * d
        return np.min(np.hypot(*delta.T), where=np.isfinite(delta).all(axis=1), initial=np.inf)

    found = []
    records = _index_records(fig)
    target = next((o for k, t, o, _, _ in records if k == panel and t in ("axes", "inset")), None)
    if target is None:
        return {"ids": []}
    if target.name != "3d":
        # Inset artists are private copies. Resolve a clicked marker back to
        # its editable source, even if several nested zooms have been used.
        source = target
        while hasattr(source, "_pfe_inset_parent"):
            source = source._pfe_inset_parent
        original = [
            c
            for c in source.collections
            if isinstance(c, PathCollection) and not hasattr(c, "_pfe_overlay_owner")
        ]
        copies = [
            c
            for c in target.collections
            if isinstance(c, PathCollection)
            and (target is source and c in original or getattr(c, "_pfe_inset_data", False))
        ]
        keys = {id(o): k for k, t, o, _, _ in records if t == "scatter"}
        for src, obj in zip(original, copies):
            if id(src) not in keys or not obj.get_visible() or np.all(obj.get_alpha() == 0):
                continue
            points = obj.get_offset_transform().transform(obj.get_offsets())
            xy = np.ma.asarray(points, dtype=float).filled(np.nan)
            if obj.get_clip_on():
                x0, y0, x1, y1 = target.bbox.extents
                xy = xy[(xy[:, 0] >= x0) & (xy[:, 0] <= x1) & (xy[:, 1] >= y0) & (xy[:, 1] <= y1)]
            dist = distance(xy, True)
            radius = 5 + 0.5 * np.sqrt(np.max(obj.get_sizes(), initial=0)) * fig.dpi / 72 * ratio[0]
            if dist <= radius:
                found.append((float(dist), -float(obj.get_zorder()), keys[id(src)]))
        return {"ids": [row[-1] for row in sorted(found)]}
    for key, kind, obj, parent, _ in records:
        if parent != panel or kind not in ("line", "scatter", "patch"):
            continue
        if (
            getattr(obj.axes, "name", "") != "3d"
            or not obj.get_visible()
            or np.all(obj.get_alpha() == 0)
        ):
            continue
        if obj.get_clip_on() and not obj.axes.bbox.contains(*pixel):
            continue
        transform = obj.get_transform()
        radius = 6.0
        priority = 0
        if isinstance(obj, Line3D):
            xy = transform.transform(obj.get_path().vertices)
            dist = distance(xy, obj.get_linestyle() in ("", "None", "none", " "))
            radius += 0.5 * obj.get_linewidth() * fig.dpi / 72 * ratio[0]
        elif isinstance(obj, Path3DCollection):
            xy = obj.get_offset_transform().transform(obj.get_offsets())
            dist = distance(xy, True)
            radius += 0.5 * np.sqrt(np.max(obj.get_sizes(), initial=0)) * fig.dpi / 72 * ratio[0]
        elif isinstance(obj, Line3DCollection):
            parts = [p.vertices for p in obj.get_paths() if len(p.vertices)]
            if parts and all(len(v) == 2 for v in parts):
                xy = transform.transform(np.asarray(parts).reshape(-1, 2))
                dist = distance(xy.reshape(-1, 2, 2))
            else:
                dist = min((distance(transform.transform(p)) for p in parts), default=math.inf)
        elif isinstance(obj, ContourSet) and not obj.filled:
            distances = []
            for contour in [obj, getattr(obj, "_pfe_extra_contours", None)]:
                if contour is None:
                    continue
                for path in contour.get_paths():
                    xy = transform.transform(path.vertices)
                    runs = (
                        np.split(xy, np.flatnonzero(path.codes == Path.MOVETO)[1:])
                        if path.codes is not None
                        else [xy]
                    )
                    distances.extend(distance(run) for run in runs if len(run))
            dist = min(distances, default=math.inf)
        elif isinstance(obj, (Poly3DCollection, ContourSet)):
            if not obj.contains(MouseEvent("button_press_event", fig.canvas, *pixel))[0]:
                continue
            priority, dist = 1, 0
        else:
            continue
        if dist <= radius:
            found.append((priority, float(dist), -float(obj.get_zorder()), key))
    return {"ids": [row[-1] for row in sorted(found)]}


def mesh_edits(edits):
    return {
        k: {name: value for name, value in props.items() if name not in CAMERA_KEYS}
        for k, props in edits.items()
        if props.keys() - CAMERA_KEYS
    }


def _encode(values, dtype):
    return base64.b64encode(np.ascontiguousarray(values, dtype=dtype)).decode("ascii")


def _colors(values, alpha=None):
    rgba = to_rgba_array(values)
    if alpha is not None and np.isscalar(alpha):
        rgba = rgba.copy()
        rgba[:, 3] = alpha
    return np.rint(np.clip(rgba, 0, 1) * 255).astype(np.uint8)


def _take(colors, indices):
    if len(colors) < 2:
        return colors
    return colors[np.asarray(indices) % len(colors)]


def _axis_info(view, fig):
    width, height = fig.canvas.get_width_height()
    axis = view.bbox
    cx, cy = view.transData.transform((0, 0))
    dx, dy = view.transData.transform((1, 1)) - [cx, cy]
    focal = view._focal_length
    labels = [view.get_xlabel(), view.get_ylabel(), view.get_zlabel()]
    return {
        "box": [axis.x0 / width, 1 - axis.y1 / height, axis.width / width, axis.height / height],
        "origin": [cx / width, 1 - cy / height],
        "scale": [dx / width, dy / height],
        "aspect": view._roll_to_vertical(view.get_box_aspect()).tolist(),
        "distance": float(view._dist),
        "focal": float(focal) if np.isfinite(focal) else 1,
        "labels": [t[:80] for t in labels],
        "frame": bool(view._axis3don),
        "grid": bool(getattr(view, "_draw_grid", True)) and any(
            axis.gridlines.get_visible() for axis in (view.xaxis, view.yaxis, view.zaxis)
        ),
        "background": _colors(fig.get_facecolor()).ravel().tolist(),
        "units": fig.dpi / 72,
    }


def _backdrop(view, fig, screen=None):
    """Render the stationary elements once, leaving the target XYZ data out.

    This uses a private Agg buffer. It never hides or draws into the cached
    canvas, so screenshots, undo and linked previews keep their accepted image.
    """
    import io

    from matplotlib.backends.backend_agg import RendererAgg
    from PIL import Image

    width, height = fig.canvas.get_width_height()
    rect = view.bbox
    left, right = (
        max(0, math.floor(rect.x0 - 0.26 * rect.width)),
        min(width, math.ceil(rect.x1 + 0.26 * rect.width)),
    )
    top = max(0, math.floor(height - rect.y1 - 0.20 * rect.height))
    bottom = min(height, math.ceil(height - rect.y0 + 0.22 * rect.height))
    if left >= right or top >= bottom:
        return {}
    renderer = RendererAgg(width, height, fig.dpi)
    fig.patch.draw(renderer)
    for item in sorted(fig.get_children(), key=lambda o: o.get_zorder()):
        if item is view or item is fig.patch or not item.get_visible():
            continue
        if screen is None:
            item.draw(renderer)
        else:
            screen.draw_static(item, renderer)
    for item in (view.title, view._left_title, view._right_title, view.get_legend(), *view.texts):
        if item is not None and item.get_visible() and not hasattr(item, "get_position_3d"):
            item.draw(renderer)
    region = Image.frombuffer("RGBA", (width, height), renderer.buffer_rgba(), "raw", "RGBA", 0, 1)
    with io.BytesIO() as data:
        region.crop((left, top, right, bottom)).save(data, format="PNG", compress_level=1)
        image = base64.b64encode(data.getvalue()).decode("ascii")
    return {
        "backdrop": "data:image/png;base64," + image,
        "crop": [left / width, top / height, (right - left) / width, (bottom - top) / height],
    }


def _faces(obj, budget):
    """Get the unprojected polygons in their native order on MPL 3.10 and 3.11."""
    if hasattr(obj, "_faces"):
        raw = obj._faces
        invalid = getattr(obj, "_invalid_vertices", None)
    elif hasattr(obj, "_segslices"):
        parts = obj._segslices
        if not parts:
            return None
        n = parts[0].stop - parts[0].start
        if all(seg.stop - seg.start == n for seg in parts):
            raw = obj._vec[:3].T.reshape(-1, n, 3)
        else:
            count = min(len(parts), budget // 6)
            idx = np.linspace(0, len(parts) - 1, count, dtype=int)
            raw = [obj._vec[:3, parts[i]].T for i in idx]
            tris, order = [], []
            for i, face in zip(idx, raw, strict=True):
                for j in range(1, len(face) - 1):
                    tris.append(face[[0, j, j + 1]])
                    order.append(i)
                    if len(tris) >= budget // 3:
                        break
                if len(tris) >= budget // 3:
                    break
            return (np.asarray(tris), np.asarray(order)) if tris else None
        invalid = None
    else:
        return None
    if not len(raw) or raw.shape[1] < 3:
        return None
    size = raw.shape[1]
    n = len(raw)
    max_faces = max(1, budget // (3 * (size - 2)))
    # Detect contiguous rows in a grid emitted by plot_surface, including
    # rectangular grids. Do not bridge arbitrary or masked polygons.
    if size == 4 and n > max_faces and not (np.ndim(invalid) == 2 and np.any(invalid)):
        row_breaks = np.flatnonzero(np.any(raw[1:, 0] != raw[:-1, 1], axis=1))
        cols = int(row_breaks[0]) + 1 if len(row_breaks) else 0
        if (
            cols > 1
            and n % cols == 0
            and n > cols
            and np.array_equal(row_breaks, np.arange(cols - 1, n - 1, cols))
            and np.array_equal(raw[:-cols, 3], raw[cols:, 0])
        ):
            rows = n // cols
            step = math.ceil(math.sqrt(n / max_faces))
            y, x = np.meshgrid(np.arange(0, rows, step), np.arange(0, cols, step), indexing="ij")
            first = y.ravel() * cols + x.ravel()
            right = np.minimum(x.ravel() + step, cols) - x.ravel() - 1
            down = (np.minimum(y.ravel() + step, rows) - y.ravel() - 1) * cols
            quad = np.stack(
                [
                    raw[first, 0],
                    raw[first + right, 1],
                    raw[first + down + right, 2],
                    raw[first + down, 3],
                ],
                axis=1,
            )
            return quad[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3, 3), np.repeat(first, 2)
    idx = np.linspace(0, n - 1, min(n, max_faces), dtype=int)
    poly = raw[idx]
    # Quads and the perimeter polygons of a decimated surface use a fan.
    j = np.arange(1, min(size - 1, 1 + budget // 3))
    faces = np.column_stack((np.zeros(len(j), int), j, j + 1))
    tris = poly[:, faces, :].reshape(-1, 3, 3)
    order = np.repeat(idx, len(faces))
    if np.ndim(invalid) == 2:
        valid = ~invalid[idx][:, faces].any(axis=2).ravel()
        return tris[valid], order[valid]
    return tris, order


def _packet(mode, xyz, colors, **kwargs):
    return {"mode": mode, "xyz": _encode(xyz, "<f4"), "colors": _encode(colors, "u1"), **kwargs}


def _sample_artist(obj, ax, budget):
    """Yield batches of points, triangles or polylines. Skip unsupported extra artists."""

    def in_view(xyz):
        valid = np.isfinite(xyz).all(axis=-1)
        if getattr(obj, "_axlim_clip", False):
            valid &= (np.abs(xyz) <= 0.50000001).all(axis=-1)
        return valid

    if isinstance(obj, ContourSet) and hasattr(obj, "_3dverts_codes"):
        colors = _colors(obj.get_facecolors() if obj.filled else obj.get_edgecolors())
        widths = obj.get_linewidths()
        paths = obj._3dverts_codes
        count = sum(len(v) for v, _ in paths)
        step = max(1, math.ceil(count / budget))
        for k, (v, codes) in enumerate(paths):
            if len(v) < 2 or not len(colors):
                continue
            markers = np.zeros(len(v), dtype=bool) if codes is None else codes == Path.MOVETO
            markers[0] = True
            keep = markers | np.roll(markers, -1)
            keep[::step] = True
            xyz = _positions(v[keep], ax)
            flags = markers[keep]
            if getattr(obj, "_axlim_clip", False):
                xyz, kinds = _clip_contour_path(
                    xyz, None if codes is None else codes[keep], obj.filled
                )
                if not len(xyz):
                    continue
                flags = np.zeros(len(xyz), dtype=bool) if kinds is None else kinds == Path.MOVETO
                flags[0] = True
            valid = in_view(xyz)
            flags[1:] |= ~valid[:-1]
            yield _packet(
                "fill" if obj.filled else "path",
                xyz[valid],
                colors[k % len(colors)],
                starts=_encode(flags[valid], "u1"),
                width=float(widths[k % len(widths)]),
            )
    elif isinstance(obj, Poly3DCollection):
        data = _faces(obj, budget)
        if data is None:
            return
        faces, indices = data
        colors = _colors(obj._facecolor3d, obj.get_alpha())
        mode = getattr(obj, "_pfe_surface_style", {}).get("surfaceMode")
        if mode in ("mesh","both"):
            edges = _colors(obj.get_edgecolors(), obj.get_alpha())
            if len(edges):
                sample = faces[::max(1,math.ceil(len(faces)*4/budget))]
                strip = _positions(sample[:, [0,1,2,0]], ax).reshape(-1,3)
                flags = np.zeros(len(strip),dtype=bool)
                flags[::4] = True
                yield _packet("path",strip,edges[0],starts=_encode(flags,"u1"),width=float(obj.get_linewidths()[0]))
        if mode == "mesh" or not len(colors):
            return
        xyz = _positions(faces, ax).reshape(-1, 3, 3)
        if getattr(obj, "_axlim_clip", False) and (np.abs(xyz) > 0.5).any():
            clipped, counts = _clip_faces_box(xyz, np.full(len(xyz), 3))
            idx, j = np.nonzero(np.arange(1, clipped.shape[1] - 1)[None, :] < counts[:, None] - 1)
            j = j + 1
            if len(idx) > budget // 3:
                subset = np.linspace(0, len(idx) - 1, budget // 3, dtype=int)
                idx, j = idx[subset], j[subset]
            xyz = np.stack((clipped[idx, 0], clipped[idx, j], clipped[idx, j + 1]), axis=1)
            indices = indices[idx]
        valid = in_view(xyz).all(axis=1)
        rgb = _take(colors, indices[valid])
        yield _packet("mesh", xyz[valid], rgb)
    elif isinstance(obj, Path3DCollection):
        n = len(obj._offsets3d[0])
        indices = np.linspace(0, n - 1, min(n, MAX_POINTS, budget), dtype=int)
        pts = np.ma.column_stack([np.ma.asarray(c)[indices] for c in obj._offsets3d])
        xyz = _positions(pts, ax)
        valid = in_view(xyz)
        colors = _colors(obj._facecolors, obj.get_alpha())
        if not len(colors):
            colors = _colors(obj._edgecolors, obj.get_alpha())
        if not len(colors):
            return
        yield _packet(
            "points",
            xyz[valid],
            _take(colors, indices[valid]),
            width=math.sqrt(float(np.median(obj._sizes3d))) if len(obj._sizes3d) else 3,
        )
    elif isinstance(obj, Line3D):
        values = obj.get_data_3d()
        n = len(values[0])
        if not n:
            return
        ids = np.linspace(0, n - 1, min(n, budget), dtype=int)
        xyz = _positions(np.ma.column_stack([np.ma.asarray(c)[ids] for c in values]), ax)
        valid = in_view(xyz)
        colors = _colors(to_rgba(obj.get_color(), obj.get_alpha()))
        if obj.get_linestyle() not in ("None", "none", "", " "):
            starts = valid & ~np.roll(valid, 1)
            starts[0] = True
            path, flags = xyz[valid], starts[valid]
            if getattr(obj, "_axlim_clip", False):
                path, flags = _clip_line_path(xyz)
            yield _packet(
                "path", path, colors, starts=_encode(flags, "u1"), width=float(obj.get_linewidth())
            )
        if obj.get_marker() not in ("None", "none", None, "", " "):
            yield _packet("points", xyz[valid], colors, width=float(obj.get_markersize()))
    elif isinstance(obj, Line3DCollection):
        parts = obj._segments3d
        n = sum(len(a) for a in parts)
        if not n:
            return
        step = max(1, math.ceil(n / budget))
        chosen = []
        starts = []
        for i, arr in enumerate(parts):
            if len(arr) < 2 or (len(arr) <= 4 and i % step):
                continue
            seg = arr[::step] if len(arr) > 4 else arr
            chosen.append(seg)
            starts.append(len(seg))
        if not chosen:
            return
        xyz = _positions(np.ma.concatenate(chosen), ax)
        flags = np.zeros(len(xyz), dtype=bool)
        flags[np.cumsum(starts) - starts] = True
        if getattr(obj, "_axlim_clip", False):
            xyz, flags = _clip_line_path(xyz, flags)
        valid = in_view(xyz)
        flags[1:] |= ~valid[:-1]
        colors = _colors(obj.get_edgecolors())
        if len(colors):
            yield _packet(
                "path",
                xyz[valid],
                colors[0],
                starts=_encode(flags[valid], "u1"),
                width=float(obj.get_linewidths()[0]),
            )


def orbit_data(fig, ax, screen=None):
    view = getattr(ax, "_pfe_surface_axes", ax)
    if view.name != "3d" or not view.get_visible():
        raise ValueError("Select a visible 3D view.")
    meta = _axis_info(view, fig)
    try:
        meta.update(_backdrop(view, fig, screen))
    except (ValueError, RuntimeError, TypeError, AttributeError):
        # Custom artists can require the original renderer. Keep the interactive
        # geometry and use the figure face color for this transient view.
        pass
    objects = [a for a in [*view.collections, *view.lines] if a.get_visible()]
    packets = []
    left = MAX_VERTICES
    for i, obj in enumerate(objects[:MAX_ARTISTS]):
        if left <= 2:
            break
        budget = max(3, left // min(len(objects) - i, 16))
        try:
            for part in _sample_artist(obj, view, budget):
                # Three float32 values per vertex. Bound all transfers even
                # for atypical meshes and contours with many small paths.
                n = len(part["xyz"]) // 16
                if not n or n > left or len(packets) >= 512:
                    continue
                packets.append(part)
                left -= n
        except (AttributeError, ValueError, TypeError, IndexError, OverflowError):
            # A preview can still show the remaining series and camera axes.
            continue
    return {**meta, "batches": packets, "vertices": MAX_VERTICES - left}
