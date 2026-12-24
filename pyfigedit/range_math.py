"""Scale-aware fitting. These helpers are also embedded in independent exports."""

from .spatial_clip import _clip_segments


def _guard_tick_density(axis, low, high):
    """Bound fixed-step allocations before a Locator can construct its array."""
    from matplotlib.ticker import MultipleLocator

    for loc in (axis.get_major_locator(), axis.get_minor_locator()):
        if isinstance(loc, MultipleLocator):
            step = getattr(getattr(loc, "_edge", None), "step", None)
            if step and abs(float(high) - float(low)) / step > 998:
                raise ValueError("Over 1,000 ticks. Narrow the limits or increase spacing.")


def _format_value(axis, value):
    try:
        if "date" in type(axis.get_converter()).__name__.lower():
            from matplotlib import dates as mdates

            return (
                mdates.num2date(value, tz=axis.get_units())
                .strftime("%Y-%m-%d %H:%M:%S")
                .removesuffix(" 00:00:00")
            )
        if "category" in type(axis.get_converter()).__module__:
            return axis.get_major_formatter()(value) or f"{value:.5g}"
    except (ValueError, OverflowError, TypeError):
        pass
    return f"{value:.5g}"


def _sample_at_x(ax, source, x):
    """Look up a unique, finite measured point. No interpolation or nearest-x substitution."""
    import numpy as np
    from matplotlib.collections import PathCollection

    kind, by, key = source.split(":", 2)
    if (
        kind not in ("line", "scatter")
        or by not in ("gid", "label")
        or not key
        or (by == "label" and key.startswith("_"))
    ):
        raise ValueError("Invalid sample series ID.")
    if "category" in type(ax.xaxis.get_converter()).__module__:
        raise ValueError("Cannot link samples on a categorical X axis.")
    sources = []
    for obj in ax.lines if kind == "line" else ax.collections:
        if hasattr(obj, "_pfe_overlay_owner") and not getattr(obj, "_pfe_inset_copy", False):
            continue
        if getattr(obj, "get_" + by)() != key:
            continue
        if kind == "line" and obj.get_transform() is ax.transData:
            sources.append(obj.get_xydata())
        if (
            kind == "scatter"
            and isinstance(obj, PathCollection)
            and obj.get_offset_transform() is ax.transData
        ):
            sources.append(obj.get_offsets())
    if len(sources) != 1:
        raise ValueError("No unique matching series.")
    data = np.ma.asarray(sources[0], dtype=float).filled(np.nan)
    rows = data[data[:, 0] == x]
    if len(rows) != 1 or not np.isfinite(rows[0, 1]):
        raise ValueError(f"No unique valid sample at X={x:.12g}.")
    return float(rows[0, 1])


def _visible_scatter(artist):
    """Discard zero-area or transparent markers, including per-sample styles."""
    import numpy as np

    points = artist.get_offsets()
    count = len(points)
    if not count:
        return points

    def cycle(data, fallback):
        arr = np.asarray(data, dtype=float).reshape(-1)
        if not len(arr):
            return fallback
        return arr[0] if len(arr) == 1 else (arr if len(arr) == count else np.resize(arr, count))

    sizes = cycle(artist.get_sizes(), 1)
    faces = cycle(artist.get_facecolors()[:, 3], 0)
    edges = cycle(artist.get_edgecolors()[:, 3], 0)
    widths = cycle(artist.get_linewidths(), 1)
    alpha = artist.get_alpha()
    painted = (faces > 0) | ((edges > 0) & (widths > 0))
    if alpha is not None:
        painted = painted & (cycle(alpha, 1) > 0)
    return points[np.broadcast_to((sizes > 0) & painted, (count,))]


def _visible_stroke(line):
    from matplotlib.colors import to_rgba

    if line.get_linestyle() in ("None", "none", "", " ") or line.get_linewidth() <= 0:
        return False
    alpha = line.get_alpha()
    if to_rgba(line.get_color(), alpha)[-1] > 0:
        return True
    gap = line.get_gapcolor()
    return gap is not None and line.is_dashed() and to_rgba(gap, alpha)[-1] > 0


def _visible_markers(line):
    from numbers import Integral

    import numpy as np
    from matplotlib.colors import to_rgba
    from matplotlib.lines import _mark_every_path
    from matplotlib.path import Path

    if str(line.get_marker()) in ("None", "none", "", " ") or line.get_markersize() <= 0:
        return np.empty((0, 2))
    alpha = line.get_alpha()
    fill = to_rgba(line.get_markerfacecolor(), alpha)[-1]
    if line.get_fillstyle() not in ("full", "none"):
        fill = max(fill, to_rgba(line.get_markerfacecoloralt(), alpha)[-1])
    if fill <= 0 and (
        line.get_markeredgewidth() <= 0 or to_rgba(line.get_markeredgecolor(), alpha)[-1] <= 0
    ):
        return np.empty((0, 2))
    points = line.get_xydata()
    every = line.get_markevery()
    if every is None:
        return points
    # Slice before coordinate conversion to keep snapped sample values exact.
    if isinstance(every, Integral):
        return points[::every]
    if isinstance(every, tuple) and len(every) == 2 and all(isinstance(n, Integral) for n in every):
        return points[every[0] :: every[1]]
    if isinstance(every, (list, np.ndarray, slice)):
        return points[every]
    ax = line.axes
    path = ax.transData.transform_path_non_affine(Path(points))
    visible = _mark_every_path(every, path, ax.transData.get_affine(), ax)
    return ax.transData.inverted().transform(ax.transData.get_affine().transform(visible.vertices))


def _fit_view(obj, dimension, mode, margin):
    """Return axis endpoints from visible observations, without editing the data."""
    import numpy as np
    from matplotlib.collections import (
        LineCollection,
        PathCollection,
        PolyCollection,
        QuadMesh,
    )
    from matplotlib.container import BarContainer
    from matplotlib.contour import ContourSet
    from matplotlib.path import Path

    if dimension not in ("x", "y") or mode not in ("data", "window"):
        raise ValueError("Check axis and fitting mode.")
    if not 0 <= margin <= 2:
        raise ValueError("Use margins from 0 to 200%.")
    if obj.name != "rectilinear":
        raise ValueError("Auto fit requires 2D Cartesian axes.")
    target = obj.xaxis if dimension == "x" else obj.yaxis
    siblings = getattr(obj, "get_shared_" + dimension + "_axes")().get_siblings(obj)
    direction = target.get_view_interval()[0] > target.get_view_interval()[1]
    lo, hi = np.inf, -np.inf

    def scaled(axis, values):
        data = np.ma.asarray(values, dtype=float).filled(np.nan)
        with np.errstate(all="ignore"):
            mapped = np.ma.asarray(axis.get_transform().transform(data), dtype=float).filled(np.nan)
        valid = np.isfinite(data) & np.isfinite(mapped)
        if axis.get_scale() == "log":
            valid &= data > 0
        if axis.get_scale() == "logit":
            valid &= (data > 0) & (data < 1)
        return np.where(valid, mapped, np.nan)

    def update(values):
        nonlocal lo, hi
        if values.size:
            lo, hi = min(lo, values.min()), max(hi, values.max())

    def supported(art):
        alpha = art.get_alpha()
        if alpha is not None and not np.any(np.asarray(alpha) > 0):
            return False
        return art.get_visible() and (
            getattr(art, "_pfe_inset_copy", False)
            or not (hasattr(art, "_pfe_new_props") or hasattr(art, "_pfe_overlay_owner"))
        )

    def collect(xy, connected=False, codes=None):
        if not len(xy):
            return
        a = scaled(ax.xaxis, xy[:, 0])
        b = scaled(ax.yaxis, xy[:, 1])
        value, other = (a, b) if dimension == "x" else (b, a)
        good = np.isfinite(value) & np.isfinite(other)
        if codes is not None:
            good &= (codes != Path.STOP) & (codes != Path.CLOSEPOLY)
        if mode == "data":
            update(value[good])
            return
        update(value[good & (other >= low) & (other <= high)])
        if not connected or len(value) < 2:
            return
        # Intersect the actual rendered segments in transformed coordinates.
        # A masked gap, new subpath or marker-only series must never be bridged.
        ok = good[:-1] & good[1:]
        if codes is not None:
            ok &= codes[1:] == Path.LINETO
        for edge in (low, high):
            left, right = other[:-1], other[1:]
            cross = ok & (((left < edge) & (right > edge)) | ((right < edge) & (left > edge)))
            if np.any(cross):
                t = (edge - left[cross]) / (right[cross] - left[cross])
                update((1 - t) * value[:-1][cross] + t * value[1:][cross])

    def intersects(axis, left, right):
        a, b = scaled(axis, left), scaled(axis, right)
        # A log-scaled rectangle can straddle the axis domain boundary.
        if axis.get_scale() in ("log", "logit"):
            a, b = np.where(left <= 0, -np.inf, a), np.where(right <= 0, -np.inf, b)
            if axis.get_scale() == "logit":
                a, b = np.where(left >= 1, np.inf, a), np.where(right >= 1, np.inf, b)
        valid = np.isfinite(a) | np.isfinite(b)
        if mode == "window":
            valid &= (np.fmin(a, b) < high) & (np.fmax(a, b) > low)
        return valid

    def rectangles(x0, x1, y0, y1):
        # Bars, image pixels, and rectilinear meshes occupy areas, not just vertices.
        edges = [np.atleast_1d(v) for v in (x0, x1, y0, y1)]
        if dimension == "y":
            edges = edges[2:] + edges[:2]
        valid = intersects(other_axis, *edges[2:])
        for edge in edges[:2]:
            values = scaled(target, edge)
            update(values[valid & np.isfinite(values)])

    def raster(artist, xedges, yedges):
        samples = np.ma.asarray(artist.get_array())
        if samples.ndim < 2 or samples.shape[:2] != (len(yedges) - 1, len(xedges) - 1):
            rectangles(xedges[0], xedges[-1], yedges[0], yedges[-1])
            return
        cells = np.ones(samples.shape[:2], dtype=bool)
        if samples.ndim == 3 and samples.shape[-1] == 4:
            cells &= samples[..., 3].filled(0) > 0
        if np.ma.is_masked(samples) and (samples.ndim > 2 or artist.get_cmap().get_bad()[-1] == 0):
            hidden = np.ma.getmaskarray(samples)
            cells &= ~(hidden.any(axis=-1) if hidden.ndim > 2 else hidden)
        alpha = artist.get_alpha()
        if np.shape(alpha) == cells.shape:
            cells &= np.asarray(alpha) > 0
        main, other = yedges, xedges
        if dimension == "x":
            main, other = other, main
            cells = cells.T
        columns = intersects(other_axis, other[:-1], other[1:])
        rows = np.any(cells, axis=1, where=columns[None, :])
        for edge in (main[:-1], main[1:]):
            values = scaled(target, edge[rows])
            update(values[np.isfinite(values)])

    for ax in siblings:
        if ax.name != "rectilinear" or not ax.get_visible():
            continue
        other_axis = ax.yaxis if dimension == "x" else ax.xaxis
        if mode == "window":
            low, high = sorted(scaled(other_axis, other_axis.get_view_interval()))
            if not np.isfinite([low, high]).all():
                raise ValueError("Check the opposite axis limits.")
        for line in ax.lines:
            if not supported(line) or line.get_transform() is not ax.transData:
                continue
            path = line.get_path()
            if _visible_stroke(line):
                collect(path.vertices, True, path.codes)
            else:
                collect(_visible_markers(line))
        for collection in ax.collections:
            if not supported(collection):
                continue
            if isinstance(collection, PathCollection):
                if collection.get_offset_transform() is ax.transData:
                    collect(_visible_scatter(collection))
                continue
            if collection.get_transform() is not ax.transData:
                continue
            if isinstance(collection, QuadMesh):
                coords = collection.get_coordinates()
                if coords.ndim == 3 and coords.size:
                    # Bounds of the mesh cells intersecting the current window.
                    if np.all(coords[:, :, 0] == coords[:1, :, 0]) and np.all(
                        coords[:, :, 1] == coords[:, :1, 1]
                    ):
                        raster(collection, coords[0, :, 0], coords[:, 0, 1])
                    elif mode == "data":
                        collect(coords.reshape(-1, 2))
                    else:
                        for side in (coords, coords.transpose((1, 0, 2))):
                            for row in side:
                                collect(row, True)
            elif isinstance(collection, (LineCollection, PolyCollection, ContourSet)):
                paths = collection.get_paths()
                if (
                    isinstance(collection, LineCollection)
                    and paths
                    and all(len(path.vertices) == 2 and path.codes is None for path in paths)
                ):
                    # Error bars often have tens of thousands of independent segments.
                    pairs = np.array([path.vertices for path in paths]).reshape(-1, 2)
                    codes = np.tile([Path.MOVETO, Path.LINETO], len(paths))
                    collect(pairs, True, codes)
                else:
                    for path in paths:
                        vertices, codes = path.vertices, path.codes
                        if codes is not None and Path.CLOSEPOLY in codes:
                            vertices, codes = vertices.copy(), codes.copy()
                            start = 0
                            for i in np.flatnonzero(
                                (codes == Path.MOVETO) | (codes == Path.CLOSEPOLY)
                            ):
                                if codes[i] == Path.MOVETO:
                                    start = i
                                else:
                                    vertices[i], codes[i] = vertices[start], Path.LINETO
                        collect(vertices, True, codes)
        for container in ax.containers:
            if isinstance(container, BarContainer):
                # A missing bar still has a finite baseline and width.
                bars = [
                    bounds for bar in container.patches
                    if supported(bar) and np.isfinite(bounds := bar.get_bbox().extents).all()
                ]
                if bars:
                    rectangles(*np.asarray(bars).T[[0, 2, 1, 3]])
        for image in ax.images:
            if supported(image) and image.get_transform() is ax.transData:
                x0, x1, y0, y1 = image.get_extent()
                if image.origin == "upper":
                    y0, y1 = y1, y0
                rows, columns = image.get_array().shape[:2]
                raster(image, np.linspace(x0, x1, columns + 1), np.linspace(y0, y1, rows + 1))
    if not np.isfinite([lo, hi]).all():
        scope = "visible range" if mode == "window" else "selected panel"
        raise ValueError(f"No valid data in the {scope}. Check limits and visibility.")
    if lo == hi:
        if target.get_scale() == "linear":
            lo, hi = sorted(target.get_major_locator().nonsingular(lo, hi))
        else:
            lo, hi = lo - 0.05, hi + 0.05
    pad = (hi - lo) * margin
    with np.errstate(all="ignore"):
        ends = target.get_transform().inverted().transform([lo - pad, hi + pad])
    if not np.isfinite(scaled(target, ends)).all() or ends[0] == ends[1]:
        raise ValueError("Fitted limits overflow this scale. Reduce margins.")
    for peer in siblings:
        _guard_tick_density(getattr(peer, dimension + "axis"), *ends)
    return tuple(sorted(map(float, ends), reverse=bool(direction)))


def _spatial_blocks(view):
    """Yield groups in data space. Never use Matplotlib's camera-dependent 2D paths."""
    import numpy as np
    from matplotlib.path import Path

    for obj in [*view.lines, *view.collections]:
        if not obj.get_visible() or hasattr(obj, "_pfe_new_props"):
            continue
        if obj.get_alpha() is not None and not np.any(np.asarray(obj.get_alpha()) > 0):
            continue
        if hasattr(obj, "get_data_3d"):
            kind = "points" if obj.get_linestyle() in ("None", "", " ") else "line"
            yield kind, np.ma.column_stack(obj.get_data_3d())
        elif hasattr(obj, "_offsets3d"):
            yield "points", np.ma.column_stack(obj._offsets3d)
        elif hasattr(obj, "_3dverts_codes"):
            for vertices, codes in obj._3dverts_codes:
                cuts = np.flatnonzero(codes == Path.MOVETO)[1:] if codes is not None else []
                paths = np.split(vertices, cuts)
                if getattr(obj, "filled", False):
                    yield "rings", paths
                yield from (("line", path) for path in paths)
        elif hasattr(obj, "_segments3d"):
            for path in obj._segments3d:
                yield "line", path
        elif hasattr(obj, "_faces"):
            faces = obj._faces
            mask = getattr(obj, "_invalid_vertices", False)
            if np.ndim(mask) == 2 and np.any(mask):
                faces = np.ma.array(faces, mask=np.broadcast_to(mask[..., None], faces.shape))
            yield "faces", faces
        elif hasattr(obj, "_segslices") and hasattr(obj, "_vec"):
            spans = obj._segslices
            if not spans:
                continue
            size = spans[0].stop - spans[0].start
            if size and all(s.stop - s.start == size for s in spans):
                yield "faces", obj._vec[:3].T.reshape(-1, size, 3)
            else:
                for seg in spans:
                    yield "faces", obj._vec[:3, seg].T[None, :, :]


def _fit_spatial(view, dimension, mode, margin):
    """Fit one dimension of a 3D plot, optionally intersecting both other intervals."""
    import numpy as np

    if dimension not in ("x", "y", "z") or mode not in ("data", "window"):
        raise ValueError("Choose a 3D axis and a fitting method.")
    if not 0 <= margin <= 2:
        raise ValueError("Use margins from 0 to 200%.")
    index = "xyz".index(dimension)
    target = getattr(view, dimension + "axis")
    reverse = bool(target.get_inverted())
    low, high = np.inf, -np.inf

    def transform(axis, x):
        x = np.ma.asarray(x, dtype=float).filled(np.nan)
        if axis.get_scale() == "log":
            x = np.where(x > 0, x, np.nan)
        if axis.get_scale() == "logit":
            x = np.where((x > 0) & (x < 1), x, np.nan)
        with np.errstate(all="ignore"):
            return (
                np.ma.asarray(axis.get_transform().transform(x.ravel()), dtype=float)
                .filled(np.nan)
                .reshape(x.shape)
            )

    def keep(values):
        nonlocal low, high
        valid = values[np.isfinite(values)]
        if valid.size:
            low = min(low, valid.min())
            high = max(high, valid.max())

    def clipped_edges(a, b, windows):
        # Clip whole segments, including crossings with both endpoints off screen.
        valid, left, right = _clip_segments(a, b, windows)
        delta = b - a
        for t in [left, right]:
            keep(a[valid, index] + t[valid] * delta[valid, index])

    def corners(faces, windows):
        # A window can fall entirely inside a surface cell. Interpolate its
        # corners on the same triangle fan used by the interactive renderer.
        if faces.shape[1] < 3:
            return
        d1, d2 = windows
        for x in windows[d1]:
            for y in windows[d2]:
                near = (
                    (faces[:, :, d1].min(axis=1) <= x)
                    & (faces[:, :, d1].max(axis=1) >= x)
                    & (faces[:, :, d2].min(axis=1) <= y)
                    & (faces[:, :, d2].max(axis=1) >= y)
                )
                subset = faces[near]
                if not len(subset):
                    continue
                start = subset[:, 0:1, :]
                a, b = subset[:, 1:-1, :] - start, subset[:, 2:, :] - start
                dx, dy = x - start[:, :, d1], y - start[:, :, d2]
                determinant = a[:, :, d1] * b[:, :, d2] - a[:, :, d2] * b[:, :, d1]
                with np.errstate(all="ignore"):
                    u = (dx * b[:, :, d2] - dy * b[:, :, d1]) / determinant
                    v = (a[:, :, d1] * dy - a[:, :, d2] * dx) / determinant
                    valid = (u >= 0) & (v >= 0) & (u + v <= 1)
                    keep((start[:, :, index] + a[:, :, index] * u + b[:, :, index] * v)[valid])

    siblings = view._shared_axes[dimension].get_siblings(view)
    for ax in siblings:
        if ax.name != "3d" or not ax.get_visible():
            continue
        axes = (ax.xaxis, ax.yaxis, ax.zaxis)
        windows = {
            i: sorted(transform(axis, axis.get_view_interval()))
            for i, axis in enumerate(axes)
            if i != index
        }
        for kind, block in _spatial_blocks(ax):
            if kind == "rings":
                # When a whole window is inside a filled, constant-height
                # contour, there are no visible edges to intersect. Respect
                # holes by counting rings containing the center modulo two.
                if mode == "window":
                    from matplotlib.path import Path

                    dims = list(windows)
                    center = [sum(windows[d]) / 2 for d in dims]
                    inside = False
                    level = None
                    for ring in block:
                        if len(ring) < 3 or not np.all(ring[:, index] == ring[0, index]):
                            continue
                        vertices = np.column_stack([transform(axes[d], ring[:, d]) for d in dims])
                        if Path(vertices).contains_point(center):
                            inside = not inside
                            level = ring[0, index]
                    if inside:
                        keep(transform(target, np.array([level])))
                continue
            if not np.size(block):
                continue
            block = np.ma.asarray(block)
            xyz = np.stack([transform(a, block[..., i]) for i, a in enumerate(axes)], axis=-1)
            flat = xyz.reshape(-1, 3)
            valid = np.isfinite(flat).all(axis=1)
            if mode == "window":
                for d, (lo, hi) in windows.items():
                    valid &= (flat[:, d] >= lo) & (flat[:, d] <= hi)
                if kind == "line" and len(flat) > 1:
                    clipped_edges(flat[:-1], flat[1:], windows)
                elif kind == "faces":
                    clipped_edges(flat, np.roll(xyz, -1, axis=1).reshape(-1, 3), windows)
                    corners(xyz, windows)
            keep(flat[valid, index])
    if not np.isfinite([low, high]).all():
        raise ValueError(
            "No visible 3D data in this range. Widen the other limits or fit all data."
        )
    if low == high:
        delta = abs(low) * 0.05 or 0.05
        low, high = low - delta, high + delta
    pad = (high - low) * margin
    with np.errstate(all="ignore"):
        ends = target.get_transform().inverted().transform([low - pad, high + pad])
    if not np.isfinite(transform(target, ends)).all() or ends[0] == ends[1]:
        raise ValueError("Fitted limits overflow the axis scale. Reduce margins.")
    return tuple(sorted(map(float, ends), reverse=reverse))
