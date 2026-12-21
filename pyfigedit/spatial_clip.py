"""Clip the displayed portions of native 3D geometry, preserving source arrays.

These functions are also copied into self-contained exported setters. Keep
imports local except for numpy and functools.partial, supplied by codegen.
"""

from functools import partial

import numpy as np


def _box_positions(xyz, ax, inverse=False):
    """Map data to the unit view box (or back), respecting log and reversed axes."""
    coords = np.ma.asarray(xyz, dtype=float).reshape(-1, 3).filled(np.nan).copy()
    for i, axis in enumerate((ax.xaxis, ax.yaxis, ax.zaxis)):
        limits = axis.get_view_interval()
        transform = None
        if axis.get_scale() != "linear" and hasattr(ax, "_get_scaled_limits"):
            transform = axis.get_transform()
            limits = transform.transform(limits)
        if inverse:
            coords[:, i] = (coords[:, i] + 0.5) * (limits[1] - limits[0]) + limits[0]
            if transform is not None:
                coords[:, i] = transform.inverted().transform(coords[:, i])
            coords[:, i] = np.clip(coords[:, i], *sorted(axis.get_view_interval()))
        else:
            if transform is not None:
                if axis.get_scale() == "log":
                    coords[coords[:, i] <= 0, i] = np.nan
                elif axis.get_scale() == "logit":
                    coords[(coords[:, i] <= 0) | (coords[:, i] >= 1), i] = np.nan
                coords[:, i] = np.ma.asarray(transform.transform(coords[:, i])).filled(np.nan)
            coords[:, i] = (coords[:, i] - limits[0]) / (limits[1] - limits[0]) - 0.5
    return coords


def _clip_segments(start, end, bounds):
    """Liang–Barsky intervals. Masked vertices always break the path."""
    with np.errstate(all="ignore"):
        delta = end - start
        left, right = np.zeros(len(start)), np.ones(len(start))
        for d, (lo, hi) in bounds.items():
            change = delta[:, d]
            parallel = change == 0
            misses = parallel & ((start[:, d] < lo) | (start[:, d] > hi))
            left[misses] = 2
            t0 = (lo - start[:, d]) / np.where(parallel, 1, change)
            t1 = (hi - start[:, d]) / np.where(parallel, 1, change)
            left = np.maximum(left, np.where(parallel, 0, np.minimum(t0, t1)))
            right = np.minimum(right, np.where(parallel, 1, np.maximum(t0, t1)))
        keep = (left <= right) & np.isfinite(start).all(axis=1) & np.isfinite(end).all(axis=1)
    return keep, left, right


def _clip_line_path(xyz, starts=None):
    """Clip disconnected lines with no artificial joins or extra markers."""
    if len(xyz) < 2:
        return np.empty((0, 3)), np.empty(0, dtype=bool)
    keep, left, right = _clip_segments(xyz[:-1], xyz[1:], {i: (-0.5, 0.5) for i in range(3)})
    if starts is not None:
        keep &= ~starts[1:]
    idx = np.flatnonzero(keep)
    first = (idx != np.roll(idx, 1) + 1) | (left[idx] > 0) | (np.roll(right[idx], 1) < 1)
    if len(first):
        first[0] = True
    data = xyz[idx]
    diff = xyz[idx + 1] - data
    ends = np.arange(len(idx)) + np.cumsum(first)
    out = np.empty((len(idx) + int(first.sum()), 3))
    flags = np.zeros(len(out), dtype=bool)
    out[ends] = data + diff * right[idx, None]
    flags[ends[first] - 1] = True
    out[flags] = data[first] + diff[first] * left[idx[first], None]
    return np.clip(out, -0.5, 0.5), flags


def _clip_faces_box(verts, counts):
    """Clip polygon rings against six planes, preserving face order and winding.

    Keep an empty row for hidden faces so color and scalar indices stay aligned.
    Only polygons crossing a boundary need new vertices.
    """
    if not len(verts) or not verts.shape[1]:
        return verts, counts
    counts = counts.copy()
    valid = np.arange(verts.shape[1])[None, :] < counts[:, None]
    finite = np.isfinite(verts).all(axis=-1)
    outside = np.any(
        (np.min(np.where(valid[..., None], verts, np.inf), axis=1) > 0.5)
        | (np.max(np.where(valid[..., None], verts, -np.inf), axis=1) < -0.5),
        axis=1,
    )
    counts[outside | (~finite & valid).any(axis=1)] = 0
    boundary = ((np.abs(verts) > 0.5).any(axis=-1) & valid).any(axis=1) & (counts >= 3)
    if not boundary.any():
        return verts, counts
    polygons = verts[boundary]
    sizes = counts[boundary]
    for d in range(3):
        for sign in (-1, 1):
            if not sizes.any():
                break
            row, col = np.nonzero(np.arange(polygons.shape[1])[None, :] < sizes[:, None])
            prev = polygons[row, (col - 1) % sizes[row]]
            cur = polygons[row, col]
            inside = sign * cur[:, d] <= 0.5
            crossing = inside != (sign * prev[:, d] <= 0.5)
            if inside.all():
                continue
            n = inside.astype(int) + crossing
            sizes = np.bincount(row, weights=n, minlength=len(sizes)).astype(int)
            offsets = np.cumsum(sizes) - sizes
            pos = np.cumsum(n) - 1 - offsets[row]
            polygons = np.zeros((len(sizes), int(sizes.max()), 3))
            polygons[row[inside], pos[inside]] = cur[inside]
            a, b = prev[crossing], cur[crossing]
            t = (sign * 0.5 - a[:, d]) / (b[:, d] - a[:, d])
            inter = a + t[:, None] * (b - a)
            inter[:, d] = sign * 0.5
            polygons[row[crossing], pos[crossing] - inside[crossing].astype(int)] = inter
    counts[boundary] = np.where(sizes >= 3, sizes, 0)
    width = max(verts.shape[1], polygons.shape[1])
    out = np.zeros((len(verts), width, 3))
    out[:, : verts.shape[1]] = verts
    out[boundary, : polygons.shape[1]] = np.clip(polygons, -0.5, 0.5)
    return out, counts


def _clip_contour_path(xyz, codes, filled):
    """Retain contour holes, islands and empty levels through clipping."""
    from matplotlib.path import Path

    if not len(xyz):
        return xyz, codes
    if np.isfinite(xyz).all() and np.max(np.abs(xyz)) <= 0.5:
        return xyz, codes
    starts = np.zeros(len(xyz), dtype=bool) if codes is None else codes == Path.MOVETO
    starts[0] = True
    if not filled:
        clipped, flags = _clip_line_path(xyz, starts)
        return clipped, np.where(flags, Path.MOVETO, Path.LINETO).astype(np.uint8)
    parts = []
    for ring in np.split(xyz, np.flatnonzero(starts)[1:]):
        if len(ring) < 3:
            continue
        poly, counts = _clip_faces_box(ring[None, :, :], np.array([len(ring)]))
        if counts[0]:
            piece = poly[0, : counts[0]]
            parts.append(np.vstack((piece, piece[0])))
    if not parts:
        return np.empty((0, 3)), None
    sizes = np.cumsum([len(p) for p in parts])
    codes = np.full(sizes[-1], Path.LINETO, dtype=np.uint8)
    codes[np.r_[0, sizes[:-1]]] = Path.MOVETO
    codes[sizes - 1] = Path.CLOSEPOLY
    return np.concatenate(parts), codes


def _path_with_breaks(points, starts):
    return np.insert(points, np.flatnonzero(starts)[1:], np.nan, axis=0)


def _draw_clipped_line(line, draw, renderer):
    if not line._axlim_clip or line.get_linestyle() in ("None", "", " "):
        return draw(renderer)
    original = line.get_data_3d()
    xyz = _box_positions(np.ma.column_stack(original), line.axes)
    if not (np.abs(xyz) > 0.5).any():
        return draw(renderer)
    clipped, starts = _clip_line_path(xyz)
    if not len(clipped):
        return draw(renderer)
    # Render markers on the actual samples, never on interpolated endpoints.
    from matplotlib.markers import MarkerStyle

    marker = line._marker
    style = line._linestyle
    try:
        line._verts3d = tuple(_box_positions(_path_with_breaks(clipped, starts), line.axes, True).T)
        line._marker = MarkerStyle("None")
        draw(renderer)
        if marker and np.any((np.abs(xyz) <= 0.5).all(axis=1)):
            projected = line.get_data()
            line._verts3d = original
            line._marker = marker
            line._linestyle = "None"
            draw(renderer)
            line.set_data(*projected)
    finally:
        line._marker = marker
        line._linestyle = style
        line._verts3d = original


def _project_surface(obj, project):
    """Clip only the projected mesh, retaining the complete input grid."""
    if not obj._axlim_clip:
        return project()
    ax = obj.axes
    saved = {}

    def temporary(name, value):
        saved[name] = getattr(obj, name)
        setattr(obj, name, value)

    try:
        modern = hasattr(obj, "_faces")
        if modern:
            faces = obj._faces
            mask = obj._invalid_vertices
            counts = np.full(len(faces), faces.shape[1], int)
            if np.ndim(mask) == 2 and mask.any():
                counts -= mask.sum(axis=1)
                if np.any(mask[:, :-1] & ~mask[:, 1:]):
                    return project()
        else:
            spans = obj._segslices
            counts = np.array([s.stop - s.start for s in spans], dtype=int)
            if not len(counts):
                return project()
            if counts.max() == counts.min():
                faces = obj._vec[:3].T.reshape(len(spans), -1, 3)
            else:
                faces = np.zeros((len(spans), counts.max(), 3))
                for i, s in enumerate(spans):
                    faces[i, : counts[i]] = obj._vec[:3, s].T
        xyz = _box_positions(faces, ax).reshape(faces.shape)
        if not (np.abs(xyz) > 0.5).any():
            return project()
        xyz, counts = _clip_faces_box(xyz, counts)
        clipped = _box_positions(xyz, ax, True).reshape(xyz.shape)
        invalid = np.arange(xyz.shape[1])[None, :] >= counts[:, None]
        if modern:
            temporary("_faces", clipped)
            temporary("_invalid_vertices", invalid)
        else:
            clipped[invalid] = np.nan
            saved.update(_vec=obj._vec, _segslices=obj._segslices)
            obj._get_vector([p[:n] if n else p[:1] for p, n in zip(clipped, counts)])
        temporary("_axlim_clip", False)
        return project()
    finally:
        for name, value in saved.items():
            setattr(obj, name, value)


def _project_clipped(obj, project):
    if not obj._axlim_clip:
        return project()
    saved = {}

    def temporary(name, value):
        saved[name] = getattr(obj, name)
        setattr(obj, name, value)

    ax = obj.axes
    try:
        if hasattr(obj, "_3dverts_codes"):
            paths = []
            for v, codes in obj._3dverts_codes:
                xyz = _box_positions(v, ax)
                clipped, kinds = _clip_contour_path(xyz, codes, getattr(obj, "filled", False))
                paths.append((_box_positions(clipped, ax, True), kinds))
            temporary("_3dverts_codes", paths)
        elif hasattr(obj, "_segments3d"):
            parts = []
            segments = obj._segments3d
            if len(segments) and all(len(p) == 2 for p in segments):
                xyz = _box_positions(np.ma.asarray(segments), ax).reshape(-1, 2, 3)
                keep, lo, hi = _clip_segments(
                    xyz[:, 0], xyz[:, 1], {i: (-0.5, 0.5) for i in range(3)}
                )
                out = np.full_like(xyz, np.nan)
                a = xyz[keep, 0]
                d = xyz[keep, 1] - a
                out[keep, 0] = a + lo[keep, None] * d
                out[keep, 1] = a + hi[keep, None] * d
                parts = _box_positions(out, ax, True).reshape(-1, 2, 3)
            else:
                for p in segments:
                    xyz, flags = _clip_line_path(_box_positions(p, ax))
                    seg = _path_with_breaks(xyz, flags)
                    parts.append(
                        _box_positions(seg, ax, True) if len(seg) else np.full((2, 3), np.nan)
                    )
            temporary("_segments3d", parts)
        elif getattr(obj, "_codes3d", None) is None and (
            hasattr(obj, "_faces") or hasattr(obj, "_vec")
        ):
            return _project_surface(obj, project)
        else:
            return project()
        temporary("_axlim_clip", False)
        return project()
    finally:
        for name, value in saved.items():
            setattr(obj, name, value)


def _clip_artist_to_box(obj):
    """Use Matplotlib for projection and drawing, supplying clipped coordinates only while drawing."""
    if not hasattr(obj, "_axlim_clip"):
        return
    obj._axlim_clip = True
    obj.stale = True
    if getattr(obj, "_pfe_box_clip", False):
        return
    if hasattr(obj, "get_data_3d") and hasattr(obj, "_verts3d"):
        obj.draw = partial(_draw_clipped_line, obj, obj.draw)
    elif hasattr(obj, "do_3d_projection") and any(
        hasattr(obj, name) for name in ("_3dverts_codes", "_segments3d", "_faces", "_segslices")
    ):
        obj.do_3d_projection = partial(_project_clipped, obj, obj.do_3d_projection)
    else:
        return
    obj._pfe_box_clip = True
