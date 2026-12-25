def make_figure(database='results.sqlite', span=1.0):
    """Plot both sensors. Span scales the width of the illustrative bands."""

    def _figure_builder():
        import matplotlib.pyplot as plt

        def make_figure(database='results.sqlite', span=1.0):
            """Plot both sensors. Span scales the width of the illustrative bands."""
            data = load_results(database)['response']
            print(f"SQLite query - {len(data['a']['x'])} samples")
            fig, ax = plt.subplots(figsize=(6.1, 3.7), layout='constrained')
            ax.set_gid('response')
            for key, hue, name in (('a', '#305BAC', 'Sensor A'), ('b', '#C25B32', 'Sensor B')):
                series = data[key]
                t, y = (series['x'], series['y'])
                delta = span * series['sigma']
                ax.fill_between(t, y - delta, y + delta, color=hue, alpha=0.2, lw=0, gid=f'band_{key}')
                ax.plot(t, y, color=hue, lw=1.7, label=name, gid=f'trace_{key}')
            ax.annotate('Input on', xy=(1.5, 0.1), xytext=(30, 44), textcoords='offset points', arrowprops={'arrowstyle': '->'}, color='#35435B', fontsize=9, gid='onset')
            ax.set(xlim=(0, 12), ylim=(-0.1, 1.18), xlabel='Elapsed time (s)', ylabel='Response (V)')
            ax.spines[['top', 'right']].set_visible(False)
            ax.grid(axis='y', color='#E5E8EF', lw=0.6)
            ax.set_axisbelow(True)
            ax.legend(loc='lower right', frameon=False)
            return apply_pyfigedit(fig)

        def load_results(database='results.sqlite'):
            """Read the final numeric arrays as results[panel][series][field]."""
            import json
            import sqlite3
            from contextlib import closing
            from io import BytesIO
            from pathlib import Path
            import numpy as np
            results = {}
            uri = Path(database).expanduser().resolve().as_uri() + '?mode=ro'
            with closing(sqlite3.connect(uri, uri=True)) as db:
                db.execute('PRAGMA trusted_schema = OFF')
                rows = db.execute('SELECT panel, series, field, data, mask, dtype, shape FROM results ORDER BY panel, series, field')
                for panel, series, field, data, mask, dtype, shape in rows:
                    array = np.load(BytesIO(data), allow_pickle=False)
                    if str(array.dtype) != dtype or list(array.shape) != json.loads(shape):
                        raise ValueError(f'Invalid array metadata for {panel}/{series}/{field}')
                    if mask is not None:
                        mask = np.load(BytesIO(mask), allow_pickle=False)
                        if mask.dtype != bool or mask.shape != array.shape:
                            raise ValueError(f'Invalid mask for {panel}/{series}/{field}')
                        array = np.ma.array(array, mask=mask)
                    results.setdefault(panel, {}).setdefault(series, {})[field] = array
            return results

        def apply_pyfigedit(fig):
            """Apply the saved presentation changes without altering plotted data."""
            from functools import partial
            from urllib.parse import unquote
            import numpy as np
            from matplotlib.axes import Axes
            from matplotlib.axis import Axis
            from matplotlib.collections import Collection, PathCollection, QuadMesh
            from matplotlib.colorbar import Colorbar
            from matplotlib.colors import to_rgba, to_rgba_array
            from matplotlib.container import BarContainer, ErrorbarContainer
            from matplotlib.figure import Figure
            from matplotlib.image import AxesImage
            from matplotlib.legend import Legend
            from matplotlib.lines import Line2D
            from matplotlib.patches import Patch
            from matplotlib.offsetbox import DrawingArea, VPacker
            from matplotlib.text import Text, Annotation
            from matplotlib.transforms import ScaledTranslation
            from matplotlib.ticker import LogLocator, SymmetricalLogLocator, MultipleLocator, FixedLocator, StrMethodFormatter, AutoMinorLocator, NullLocator

            def _native(obj):
                return not hasattr(obj, '_pfe_new_props') and (not hasattr(obj, '_pfe_overlay_owner'))

            def _by_gid(fig, gid):
                matches = fig.findobj(lambda item: item.get_gid() == gid and (_native(item) or hasattr(item, '_pfe_new_props')))
                matches.extend((c for ax in fig.axes for c in ax.containers if getattr(c, '_pyfigedit_gid', None) == gid))
                if len(matches) != 1:
                    raise KeyError(f'Artist gid {gid!r} is missing or is not unique')
                return getattr(matches[0], '_colorbar', matches[0])

            def _clip_segments(start, end, bounds):
                """Liang–Barsky intervals. Masked vertices always break the path."""
                with np.errstate(all='ignore'):
                    delta = end - start
                    left, right = (np.zeros(len(start)), np.ones(len(start)))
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
                return (keep, left, right)

            def _spatial_blocks(view):
                """Yield groups in data space. Never use Matplotlib's camera-dependent 2D paths."""
                import numpy as np
                from matplotlib.path import Path
                for obj in [*view.lines, *view.collections]:
                    if not obj.get_visible() or hasattr(obj, '_pfe_new_props'):
                        continue
                    if obj.get_alpha() is not None and (not np.any(np.asarray(obj.get_alpha()) > 0)):
                        continue
                    if hasattr(obj, 'get_data_3d'):
                        kind = 'points' if obj.get_linestyle() in ('None', '', ' ') else 'line'
                        yield (kind, np.ma.column_stack(obj.get_data_3d()))
                    elif hasattr(obj, '_offsets3d'):
                        yield ('points', np.ma.column_stack(obj._offsets3d))
                    elif hasattr(obj, '_3dverts_codes'):
                        for vertices, codes in obj._3dverts_codes:
                            cuts = np.flatnonzero(codes == Path.MOVETO)[1:] if codes is not None else []
                            paths = np.split(vertices, cuts)
                            if getattr(obj, 'filled', False):
                                yield ('rings', paths)
                            yield from (('line', path) for path in paths)
                    elif hasattr(obj, '_segments3d'):
                        for path in obj._segments3d:
                            yield ('line', path)
                    elif hasattr(obj, '_faces'):
                        faces = obj._faces
                        mask = getattr(obj, '_invalid_vertices', False)
                        if np.ndim(mask) == 2 and np.any(mask):
                            faces = np.ma.array(faces, mask=np.broadcast_to(mask[..., None], faces.shape))
                        yield ('faces', faces)
                    elif hasattr(obj, '_segslices') and hasattr(obj, '_vec'):
                        spans = obj._segslices
                        if not spans:
                            continue
                        size = spans[0].stop - spans[0].start
                        if size and all((s.stop - s.start == size for s in spans)):
                            yield ('faces', obj._vec[:3].T.reshape(-1, size, 3))
                        else:
                            for seg in spans:
                                yield ('faces', obj._vec[:3, seg].T[None, :, :])

            def _fit_spatial(view, dimension, mode, margin):
                """Fit one dimension of a 3D plot, optionally intersecting both other intervals."""
                import numpy as np
                if dimension not in ('x', 'y', 'z') or mode not in ('data', 'window'):
                    raise ValueError('Choose a 3D axis and a fitting method.')
                if not 0 <= margin <= 2:
                    raise ValueError('Use margins from 0 to 200%.')
                index = 'xyz'.index(dimension)
                target = getattr(view, dimension + 'axis')
                reverse = bool(target.get_inverted())
                low, high = (np.inf, -np.inf)

                def transform(axis, x):
                    x = np.ma.asarray(x, dtype=float).filled(np.nan)
                    if axis.get_scale() == 'log':
                        x = np.where(x > 0, x, np.nan)
                    if axis.get_scale() == 'logit':
                        x = np.where((x > 0) & (x < 1), x, np.nan)
                    with np.errstate(all='ignore'):
                        return np.ma.asarray(axis.get_transform().transform(x.ravel()), dtype=float).filled(np.nan).reshape(x.shape)

                def keep(values):
                    nonlocal low, high
                    valid = values[np.isfinite(values)]
                    if valid.size:
                        low = min(low, valid.min())
                        high = max(high, valid.max())

                def clipped_edges(a, b, windows):
                    valid, left, right = _clip_segments(a, b, windows)
                    delta = b - a
                    for t in [left, right]:
                        keep(a[valid, index] + t[valid] * delta[valid, index])

                def corners(faces, windows):
                    if faces.shape[1] < 3:
                        return
                    d1, d2 = windows
                    for x in windows[d1]:
                        for y in windows[d2]:
                            near = (faces[:, :, d1].min(axis=1) <= x) & (faces[:, :, d1].max(axis=1) >= x) & (faces[:, :, d2].min(axis=1) <= y) & (faces[:, :, d2].max(axis=1) >= y)
                            subset = faces[near]
                            if not len(subset):
                                continue
                            start = subset[:, 0:1, :]
                            a, b = (subset[:, 1:-1, :] - start, subset[:, 2:, :] - start)
                            dx, dy = (x - start[:, :, d1], y - start[:, :, d2])
                            determinant = a[:, :, d1] * b[:, :, d2] - a[:, :, d2] * b[:, :, d1]
                            with np.errstate(all='ignore'):
                                u = (dx * b[:, :, d2] - dy * b[:, :, d1]) / determinant
                                v = (a[:, :, d1] * dy - a[:, :, d2] * dx) / determinant
                                valid = (u >= 0) & (v >= 0) & (u + v <= 1)
                                keep((start[:, :, index] + a[:, :, index] * u + b[:, :, index] * v)[valid])
                siblings = view._shared_axes[dimension].get_siblings(view)
                for ax in siblings:
                    if ax.name != '3d' or not ax.get_visible():
                        continue
                    axes = (ax.xaxis, ax.yaxis, ax.zaxis)
                    windows = {i: sorted(transform(axis, axis.get_view_interval())) for i, axis in enumerate(axes) if i != index}
                    for kind, block in _spatial_blocks(ax):
                        if kind == 'rings':
                            if mode == 'window':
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
                        if mode == 'window':
                            for d, (lo, hi) in windows.items():
                                valid &= (flat[:, d] >= lo) & (flat[:, d] <= hi)
                            if kind == 'line' and len(flat) > 1:
                                clipped_edges(flat[:-1], flat[1:], windows)
                            elif kind == 'faces':
                                clipped_edges(flat, np.roll(xyz, -1, axis=1).reshape(-1, 3), windows)
                                corners(xyz, windows)
                        keep(flat[valid, index])
                if not np.isfinite([low, high]).all():
                    raise ValueError('No visible 3D data in this range. Widen the other limits or fit all data.')
                if low == high:
                    delta = abs(low) * 0.05 or 0.05
                    low, high = (low - delta, high + delta)
                pad = (high - low) * margin
                with np.errstate(all='ignore'):
                    ends = target.get_transform().inverted().transform([low - pad, high + pad])
                if not np.isfinite(transform(target, ends)).all() or ends[0] == ends[1]:
                    raise ValueError('Fitted limits overflow the axis scale. Reduce margins.')
                return tuple(sorted(map(float, ends), reverse=reverse))

            def _guard_tick_density(axis, low, high):
                """Bound fixed-step allocations before a Locator can construct its array."""
                from matplotlib.ticker import MultipleLocator
                for loc in (axis.get_major_locator(), axis.get_minor_locator()):
                    if isinstance(loc, MultipleLocator):
                        step = getattr(getattr(loc, '_edge', None), 'step', None)
                        if step and abs(float(high) - float(low)) / step > 998:
                            raise ValueError('Over 1,000 ticks. Narrow the limits or increase spacing.')

            def _visible_markers(line):
                from numbers import Integral
                import numpy as np
                from matplotlib.colors import to_rgba
                from matplotlib.lines import _mark_every_path
                from matplotlib.path import Path
                if str(line.get_marker()) in ('None', 'none', '', ' ') or line.get_markersize() <= 0:
                    return np.empty((0, 2))
                alpha = line.get_alpha()
                fill = to_rgba(line.get_markerfacecolor(), alpha)[-1]
                if line.get_fillstyle() not in ('full', 'none'):
                    fill = max(fill, to_rgba(line.get_markerfacecoloralt(), alpha)[-1])
                if fill <= 0 and (line.get_markeredgewidth() <= 0 or to_rgba(line.get_markeredgecolor(), alpha)[-1] <= 0):
                    return np.empty((0, 2))
                points = line.get_xydata()
                every = line.get_markevery()
                if every is None:
                    return points
                if isinstance(every, Integral):
                    return points[::every]
                if isinstance(every, tuple) and len(every) == 2 and all((isinstance(n, Integral) for n in every)):
                    return points[every[0]::every[1]]
                if isinstance(every, (list, np.ndarray, slice)):
                    return points[every]
                ax = line.axes
                path = ax.transData.transform_path_non_affine(Path(points))
                visible = _mark_every_path(every, path, ax.transData.get_affine(), ax)
                return ax.transData.inverted().transform(ax.transData.get_affine().transform(visible.vertices))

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
                    return arr[0] if len(arr) == 1 else arr if len(arr) == count else np.resize(arr, count)
                sizes = cycle(artist.get_sizes(), 1)
                faces = cycle(artist.get_facecolors()[:, 3], 0)
                edges = cycle(artist.get_edgecolors()[:, 3], 0)
                widths = cycle(artist.get_linewidths(), 1)
                alpha = artist.get_alpha()
                painted = (faces > 0) | (edges > 0) & (widths > 0)
                if alpha is not None:
                    painted = painted & (cycle(alpha, 1) > 0)
                return points[np.broadcast_to((sizes > 0) & painted, (count,))]

            def _visible_stroke(line):
                from matplotlib.colors import to_rgba
                if line.get_linestyle() in ('None', 'none', '', ' ') or line.get_linewidth() <= 0:
                    return False
                alpha = line.get_alpha()
                if to_rgba(line.get_color(), alpha)[-1] > 0:
                    return True
                gap = line.get_gapcolor()
                return gap is not None and line.is_dashed() and (to_rgba(gap, alpha)[-1] > 0)

            def _fit_view(obj, dimension, mode, margin):
                """Return axis endpoints from visible observations, without editing the data."""
                import numpy as np
                from matplotlib.collections import LineCollection, PathCollection, PolyCollection, QuadMesh
                from matplotlib.container import BarContainer
                from matplotlib.contour import ContourSet
                from matplotlib.path import Path
                if dimension not in ('x', 'y') or mode not in ('data', 'window'):
                    raise ValueError('Check axis and fitting mode.')
                if not 0 <= margin <= 2:
                    raise ValueError('Use margins from 0 to 200%.')
                if obj.name != 'rectilinear':
                    raise ValueError('Auto fit requires 2D Cartesian axes.')
                target = obj.xaxis if dimension == 'x' else obj.yaxis
                siblings = getattr(obj, 'get_shared_' + dimension + '_axes')().get_siblings(obj)
                direction = target.get_view_interval()[0] > target.get_view_interval()[1]
                lo, hi = (np.inf, -np.inf)

                def scaled(axis, values):
                    data = np.ma.asarray(values, dtype=float).filled(np.nan)
                    with np.errstate(all='ignore'):
                        mapped = np.ma.asarray(axis.get_transform().transform(data), dtype=float).filled(np.nan)
                    valid = np.isfinite(data) & np.isfinite(mapped)
                    if axis.get_scale() == 'log':
                        valid &= data > 0
                    if axis.get_scale() == 'logit':
                        valid &= (data > 0) & (data < 1)
                    return np.where(valid, mapped, np.nan)

                def update(values):
                    nonlocal lo, hi
                    if values.size:
                        lo, hi = (min(lo, values.min()), max(hi, values.max()))

                def supported(art):
                    alpha = art.get_alpha()
                    if alpha is not None and (not np.any(np.asarray(alpha) > 0)):
                        return False
                    return art.get_visible() and (getattr(art, '_pfe_inset_copy', False) or not (hasattr(art, '_pfe_new_props') or hasattr(art, '_pfe_overlay_owner')))

                def collect(xy, connected=False, codes=None):
                    if not len(xy):
                        return
                    a = scaled(ax.xaxis, xy[:, 0])
                    b = scaled(ax.yaxis, xy[:, 1])
                    value, other = (a, b) if dimension == 'x' else (b, a)
                    good = np.isfinite(value) & np.isfinite(other)
                    if codes is not None:
                        good &= (codes != Path.STOP) & (codes != Path.CLOSEPOLY)
                    if mode == 'data':
                        update(value[good])
                        return
                    update(value[good & (other >= low) & (other <= high)])
                    if not connected or len(value) < 2:
                        return
                    ok = good[:-1] & good[1:]
                    if codes is not None:
                        ok &= codes[1:] == Path.LINETO
                    for edge in (low, high):
                        left, right = (other[:-1], other[1:])
                        cross = ok & ((left < edge) & (right > edge) | (right < edge) & (left > edge))
                        if np.any(cross):
                            t = (edge - left[cross]) / (right[cross] - left[cross])
                            update((1 - t) * value[:-1][cross] + t * value[1:][cross])

                def intersects(axis, left, right):
                    a, b = (scaled(axis, left), scaled(axis, right))
                    if axis.get_scale() in ('log', 'logit'):
                        a, b = (np.where(left <= 0, -np.inf, a), np.where(right <= 0, -np.inf, b))
                        if axis.get_scale() == 'logit':
                            a, b = (np.where(left >= 1, np.inf, a), np.where(right >= 1, np.inf, b))
                    valid = np.isfinite(a) | np.isfinite(b)
                    if mode == 'window':
                        valid &= (np.fmin(a, b) < high) & (np.fmax(a, b) > low)
                    return valid

                def rectangles(x0, x1, y0, y1):
                    edges = [np.atleast_1d(v) for v in (x0, x1, y0, y1)]
                    if dimension == 'y':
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
                    main, other = (yedges, xedges)
                    if dimension == 'x':
                        main, other = (other, main)
                        cells = cells.T
                    columns = intersects(other_axis, other[:-1], other[1:])
                    rows = np.any(cells, axis=1, where=columns[None, :])
                    for edge in (main[:-1], main[1:]):
                        values = scaled(target, edge[rows])
                        update(values[np.isfinite(values)])
                for ax in siblings:
                    if ax.name != 'rectilinear' or not ax.get_visible():
                        continue
                    other_axis = ax.yaxis if dimension == 'x' else ax.xaxis
                    if mode == 'window':
                        low, high = sorted(scaled(other_axis, other_axis.get_view_interval()))
                        if not np.isfinite([low, high]).all():
                            raise ValueError('Check the opposite axis limits.')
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
                                if np.all(coords[:, :, 0] == coords[:1, :, 0]) and np.all(coords[:, :, 1] == coords[:, :1, 1]):
                                    raster(collection, coords[0, :, 0], coords[:, 0, 1])
                                elif mode == 'data':
                                    collect(coords.reshape(-1, 2))
                                else:
                                    for side in (coords, coords.transpose((1, 0, 2))):
                                        for row in side:
                                            collect(row, True)
                        elif isinstance(collection, (LineCollection, PolyCollection, ContourSet)):
                            paths = collection.get_paths()
                            if isinstance(collection, LineCollection) and paths and all((len(path.vertices) == 2 and path.codes is None for path in paths)):
                                pairs = np.array([path.vertices for path in paths]).reshape(-1, 2)
                                codes = np.tile([Path.MOVETO, Path.LINETO], len(paths))
                                collect(pairs, True, codes)
                            else:
                                for path in paths:
                                    vertices, codes = (path.vertices, path.codes)
                                    if codes is not None and Path.CLOSEPOLY in codes:
                                        vertices, codes = (vertices.copy(), codes.copy())
                                        start = 0
                                        for i in np.flatnonzero((codes == Path.MOVETO) | (codes == Path.CLOSEPOLY)):
                                            if codes[i] == Path.MOVETO:
                                                start = i
                                            else:
                                                vertices[i], codes[i] = (vertices[start], Path.LINETO)
                                    collect(vertices, True, codes)
                    for container in ax.containers:
                        if isinstance(container, BarContainer):
                            bars = [bounds for bar in container.patches if supported(bar) and np.isfinite((bounds := bar.get_bbox().extents)).all()]
                            if bars:
                                rectangles(*np.asarray(bars).T[[0, 2, 1, 3]])
                    for image in ax.images:
                        if supported(image) and image.get_transform() is ax.transData:
                            x0, x1, y0, y1 = image.get_extent()
                            if image.origin == 'upper':
                                y0, y1 = (y1, y0)
                            rows, columns = image.get_array().shape[:2]
                            raster(image, np.linspace(x0, x1, columns + 1), np.linspace(y0, y1, rows + 1))
                if not np.isfinite([lo, hi]).all():
                    scope = 'visible range' if mode == 'window' else 'selected panel'
                    raise ValueError(f'No valid data in the {scope}. Check limits and visibility.')
                if lo == hi:
                    if target.get_scale() == 'linear':
                        lo, hi = sorted(target.get_major_locator().nonsingular(lo, hi))
                    else:
                        lo, hi = (lo - 0.05, hi + 0.05)
                pad = (hi - lo) * margin
                with np.errstate(all='ignore'):
                    ends = target.get_transform().inverted().transform([lo - pad, hi + pad])
                if not np.isfinite(scaled(target, ends)).all() or ends[0] == ends[1]:
                    raise ValueError('Fitted limits overflow this scale. Reduce margins.')
                for peer in siblings:
                    _guard_tick_density(getattr(peer, dimension + 'axis'), *ends)
                return tuple(sorted(map(float, ends), reverse=bool(direction)))

            def _axis_scale(obj, dim, p):
                name = dim + 'scale'
                threshold = dim + 'linthresh'
                if name not in p and threshold not in p:
                    return
                axis = getattr(obj, dim + 'axis', None)
                spatial = obj.name == '3d'
                if axis is None or (spatial and (not hasattr(obj, '_get_scaled_limits'))):
                    raise ValueError('This Matplotlib version does not support 3D scale changes.')
                scale = p.get(name, axis.get_scale())
                if scale == axis.get_scale() and (scale != 'symlog' or threshold not in p):
                    return
                params = {}
                if scale == 'symlog' and threshold in p:
                    params['linthresh'] = p[threshold]
                    if axis.get_scale() == 'symlog':
                        transform = axis.get_transform()
                        params.update(base=transform.base, linscale=transform.linscale)
                getattr(obj, 'set_' + name)(scale, **params)
                if scale not in ('log', 'logit'):
                    return
                lo, hi = getattr(obj, 'get_' + dim + 'lim')()
                if min(lo, hi) > 0 and (scale == 'log' or max(lo, hi) < 1):
                    return
                if not all((dim + side in p for side in ('min', 'max'))):
                    fit = _fit_spatial if spatial else _fit_view
                    try:
                        lo, hi = fit(obj, dim, 'data', 0.05)
                    except ValueError as exc:
                        raise ValueError(f'Cannot fit {dim.upper()} to {scale}. Check the data or try SymLog.') from exc
                lo, hi = (p.get(dim + 'min', lo), p.get(dim + 'max', hi))
                if min(lo, hi) <= 0 or (scale == 'logit' and max(lo, hi) >= 1):
                    raise ValueError(f'Check the {dim.upper()} limits for {scale} or try SymLog.')
                getattr(obj, 'set_' + dim + 'lim')(lo, hi, **{'view_margin': 0} if spatial else {})

            def _retain_color_alpha(obj, prop, value):
                """An RGB edit changes hue while preserving an authored embedded alpha."""
                if not isinstance(value, str) or len(value) != 7 or (not value.startswith('#')):
                    return value
                try:
                    old = to_rgba_array(getattr(obj, 'get_' + prop)())
                    if len(old) and np.any((old[:, 3] > 0) & (old[:, 3] < 1)):
                        new = np.tile(to_rgba(value), (len(old), 1))
                        new[:, 3] = old[:, 3]
                        return tuple(new[0]) if len(new) == 1 else new
                except (ValueError, TypeError, AttributeError):
                    pass
                return value

            def _common(obj, props, names):
                for name in names:
                    if name in props and props[name] is not None:
                        value = props[name]
                        if name in ('color', 'facecolor', 'edgecolor', 'markerfacecolor', 'markeredgecolor'):
                            value = _retain_color_alpha(obj, name, value)
                        getattr(obj, 'set_' + name)(value)

            def _position(fig, ax, p):
                if any((k in p for k in ('x', 'y', 'w', 'h'))):
                    box = ax.get_position()
                    x, y, w, h = (box.x0, 1 - box.y1, box.width, box.height)
                    x, y, w, h = (float(p.get(k, old)) for k, old in zip(('x', 'y', 'w', 'h'), (x, y, w, h)))
                    if w <= 0 or h <= 0:
                        raise ValueError('Axes width and height must be positive')
                    ax.set_axes_locator(None)
                    ax.set_position([x, 1 - y - h, w, h])
                    ax.set_in_layout(False)

            def _preserve_explicit_limits(obj, p):
                peers = {obj}
                for axis in ('x', 'y'):
                    if any((axis + endpoint in p for endpoint in ('min', 'max'))):
                        peers.update(getattr(obj, 'get_shared_' + axis + '_axes')().get_siblings(obj))
                changes = []
                for peer in peers:
                    aspect = p.get('aspect', peer.get_aspect()) if peer is obj else peer.get_aspect()
                    if aspect != 'auto' and peer.get_adjustable() == 'datalim' and any((k in p for k in ('xmin', 'xmax', 'ymin', 'ymax'))):
                        if len(peer._twinned_axes.get_siblings(peer)) > 1:
                            raise ValueError("Explicit limits with fixed aspect and twinned axes cannot be preserved; use aspect='auto'")
                        changes.append(peer)
                for peer in changes:
                    peer.set_adjustable('box')

            def _style_spatial_grid(view, p):
                """Axes3D generates its grid from each axis' 3D grid specification."""
                for axis in (view.xaxis, view.yaxis, view.zaxis):
                    grid = axis._axinfo['grid']
                    if 'gridcolor' in p or 'gridalpha' in p:
                        alpha = p.get('gridalpha', to_rgba(grid['color'])[3])
                        grid['color'] = to_rgba(p.get('gridcolor', grid['color']), alpha)
                    if 'gridstyle' in p:
                        hidden = str(p['gridstyle']).lower() == 'none'
                        grid['linestyle'] = 'None' if hidden else p['gridstyle']
                        axis.gridlines.set_visible(not hidden)
                    if 'gridwidth' in p:
                        grid['linewidth'] = p['gridwidth']

            def _edit_axes(fig, obj, p):
                _position(fig, obj, p)
                _common(obj, p, ('visible', 'zorder'))
                _preserve_explicit_limits(obj, p)
                _axis_scale(obj, 'z', p)
                for axis in ('x', 'y'):
                    _axis_scale(obj, axis, p)
                    lo, hi = (axis + 'min', axis + 'max')
                    if lo in p or hi in p:
                        limits = getattr(obj, 'get_' + axis + 'lim')()
                        low, high = (p.get(lo, limits[0]), p.get(hi, limits[1]))
                        if low == high:
                            raise ValueError(f'{axis.upper()} limits must be different')
                        scale = getattr(obj, 'get_' + axis + 'scale')()
                        if scale == 'log' and min(low, high) <= 0:
                            raise ValueError(f'Logarithmic {axis.upper()} limits must be positive')
                        if scale == 'logit' and (not 0 < min(low, high) < max(low, high) < 1):
                            raise ValueError(f'Logit {axis.upper()} limits must lie between zero and one')
                        _guard_tick_density(getattr(obj, axis + 'axis'), low, high)
                        extra = {'view_margin': 0} if obj.name == '3d' else {}
                        getattr(obj, 'set_' + axis + 'lim')(low, high, **extra)
                if 'aspect' in p:
                    value = p['aspect']
                    obj.set_aspect(value if value in ('auto', 'equal') else float(value))
                _common(obj, p, ('facecolor',))
                if obj.name == '3d':
                    _style_spatial_grid(obj, p)
                    return
                grid_style = {out: p[key] for key, out in (('gridalpha', 'alpha'), ('gridwidth', 'linewidth'), ('gridstyle', 'linestyle')) if key in p}
                for axis, name in (('x', 'gridX'), ('y', 'gridY')):
                    if name in p:
                        obj.grid(bool(p[name]), axis=axis, which='major', **grid_style if p[name] else {})
                    elif grid_style:
                        for line in getattr(obj, 'get_' + axis + 'gridlines')():
                            line.set(**grid_style)
                    if 'gridcolor' in p:
                        for line in getattr(obj, 'get_' + axis + 'gridlines')():
                            line.set_color(_retain_color_alpha(line, 'color', p['gridcolor']))
                for name, spine in obj.spines.items():
                    if 'spines' in p:
                        spine.set_visible({'left': 'l', 'right': 'r', 'top': 't', 'bottom': 'b'}.get(name, '') in p['spines'])
                    if 'spinecolor' in p:
                        spine.set_edgecolor(_retain_color_alpha(spine, 'edgecolor', p['spinecolor']))
                    if 'spinewidth' in p:
                        spine.set_linewidth(p['spinewidth'])

            def _edit_figure(fig, obj, p):
                if 'width' in p or 'height' in p:
                    size = fig.get_size_inches() * 25.4
                    fig.set_size_inches(float(p.get('width', size[0])) / 25.4, float(p.get('height', size[1])) / 25.4, forward=False)
                _common(obj, p, ('facecolor',))

            def _families(value):
                return [name.strip() for name in value.split(',') if name.strip()]

            def _figure_translation(fig, dx, dy):
                """A displacement scales with the paper but never includes a crop origin."""
                from matplotlib.transforms import AffineDeltaTransform
                return ScaledTranslation(dx, -dy, AffineDeltaTransform(fig.transFigure))

            def _annotation_transform(obj, original_coords, dx, dy, renderer):
                return obj._get_xy_transform(renderer, original_coords) + _figure_translation(obj.get_figure(), dx, dy)

            def _offset_text(fig, obj, p):
                if 'dx' not in p and 'dy' not in p:
                    return
                dx, dy = (float(p.get('dx', 0)), float(p.get('dy', 0)))
                if isinstance(obj, Annotation):
                    if not hasattr(obj, '_pfe_anncoords'):
                        obj._pfe_anncoords = obj.anncoords
                    obj.anncoords = partial(_annotation_transform, obj, obj._pfe_anncoords, dx, dy)
                else:
                    if not hasattr(obj, '_pfe_transform'):
                        obj._pfe_transform = obj.get_transform()
                    obj.set_transform(obj._pfe_transform + _figure_translation(fig, dx, dy))
                obj._pfe_offset = (dx, dy)

            def _edit_text(fig, obj, p):
                _common(obj, p, ('text', 'color', 'weight', 'style', 'rotation', 'ha', 'va', 'alpha', 'visible'))
                if 'size' in p:
                    obj.set_fontsize(p['size'])
                if 'family' in p:
                    obj.set_fontfamily(_families(p['family']))
                if 'mathfamily' in p:
                    obj.set_math_fontfamily(p['mathfamily'])
                if 'text' in p and '$' in p['text']:
                    obj.set_parse_math(True)
                _offset_text(fig, obj, p)

            def _edit_legend(fig, obj, p):
                if 'ncols' in p:
                    old_columns = obj._legend_handle_box.get_children()
                    rows = [row for column in old_columns for row in column.get_children()]
                    count = max(1, int(p['ncols']))
                    obj.set_ncols(count)
                    q, r = divmod(len(rows), count)
                    columns, start = ([], 0)
                    for index in range(count):
                        stop = start + q + (index < r)
                        if stop > start:
                            column = VPacker(pad=0, sep=obj.labelspacing * obj._fontsize, align=old_columns[0].align if old_columns else 'baseline', children=rows[start:stop])
                            column.set_figure(fig)
                            columns.append(column)
                        start = stop
                    obj._legend_handle_box._children = columns
                    obj.stale = True
                if 'loc' in p:
                    obj.set_loc(p['loc'])
                if 'labels' in p:
                    for text, label in zip(obj.get_texts(), str(p['labels']).split('\n')):
                        text.set_text(label)
                        if '$' in label:
                            text.set_parse_math(True)
                for text in obj.get_texts():
                    _edit_text(fig, text, {k: v for k, v in p.items() if k in ('size', 'family', 'color', 'weight', 'style', 'mathfamily')})
                if 'entryfamilies' in p:
                    obj._pfe_entryfamilies = p['entryfamilies']
                    for text, family in zip(obj.get_texts(), p['entryfamilies'].split('\n')):
                        if _families(family):
                            text.set_fontfamily(_families(family))
                if 'title' in p:
                    obj.set_title(str(p['title']))
                if 'titlefamily' in p:
                    obj.get_title().set_fontfamily(_families(p['titlefamily']))
                if 'mathfamily' in p:
                    obj.get_title().set_math_fontfamily(p['mathfamily'])
                if 'titlesize' in p:
                    obj.get_title().set_fontsize(p['titlesize'])
                if 'frame' in p:
                    obj.set_frame_on(bool(p['frame']))
                for key, setter in (('facecolor', 'set_facecolor'), ('edgecolor', 'set_edgecolor'), ('framealpha', 'set_alpha')):
                    if key in p:
                        value = _retain_color_alpha(obj.get_frame(), key, p[key]) if key in ('facecolor', 'edgecolor') else p[key]
                        getattr(obj.get_frame(), setter)(value)
                _common(obj, p, ('visible', 'zorder'))
                if 'dx' in p or 'dy' in p:
                    if obj._loc == 0:
                        renderer = fig._get_renderer()
                        fig.draw(renderer)
                        bounds = obj.get_window_extent(renderer)
                        owner_transform = obj.axes.transAxes if obj.axes is not None else fig.transFigure
                        point = owner_transform.inverted().transform((bounds.x0, bounds.y0))
                        obj.set_loc('lower left')
                        obj.borderaxespad = 0
                        obj.set_bbox_to_anchor(point, transform=owner_transform)
                    if not hasattr(obj, '_pfe_anchor'):
                        obj._pfe_anchor = obj.get_bbox_to_anchor()
                    base = obj._pfe_anchor
                    dx, dy = (float(p.get('dx', 0)), float(p.get('dy', 0)))
                    obj.set_bbox_to_anchor(base, transform=_figure_translation(fig, dx, dy))
                    obj._pfe_offset = (dx, dy)

            def _edit_line(fig, obj, p):
                if 'dx' in p or 'dy' in p:
                    if obj.axes is not None:
                        raise ValueError('Data coordinates are locked. Move the axes instead.')
                    _offset_text(fig, obj, p)
                if 'label' in p and obj.axes is not None:
                    for group in obj.axes.containers:
                        if isinstance(group, ErrorbarContainer) and group.lines[0] is obj:
                            group.set_label(p['label'])
                            p = {k: v for k, v in p.items() if k != 'label'}
                            break
                _common(obj, p, ('label', 'color', 'linewidth', 'linestyle', 'marker', 'markersize', 'markevery', 'markerfacecolor', 'markeredgecolor', 'markeredgewidth', 'alpha', 'visible', 'zorder', 'rasterized'))

            def _error_style(stem, style):
                """Restyle uncertainty glyphs while keeping every measured endpoint."""
                from matplotlib.collections import PolyCollection
                ax = stem.axes
                for group in ax.containers:
                    if not isinstance(group, ErrorbarContainer) or stem not in group.lines[2]:
                        continue
                    line, caps, bars = group.lines
                    index = bars.index(stem)
                    horizontal = group.has_xerr and index == 0
                    if len(caps) not in (0, 2 * len(bars)):
                        raise ValueError('Edit one-sided limit caps individually.')
                    parts = caps[index * 2:index * 2 + 2]
                    for child in getattr(stem, '_pfe_error_artists', []):
                        child.remove()
                    stem._pfe_error_artists = []
                    stem._pfe_error_style = style
                    if line is not None:
                        line._pfe_error_style = style
                    stem.set_visible(style not in ('band', 'hidden'))
                    for cap in parts:
                        cap.set_visible(False)
                    if style in ('bars', 'hidden'):
                        return
                    segments = stem.get_segments()
                    pair = np.asarray([s if np.shape(s) == (2, 2) else np.full((2, 2), np.nan) for s in segments])
                    if not len(pair):
                        return
                    colors = stem.get_edgecolors()
                    ink = colors[0] if len(colors) else '#333333'
                    if style == 'band':
                        keep = np.isfinite(pair).all(axis=(1, 2))
                        runs = np.split(pair, np.flatnonzero(~keep) + 1)
                        faces = []
                        for run in runs:
                            run = run[np.isfinite(run).all(axis=(1, 2))]
                            if len(run) > 1:
                                faces.append(np.concatenate((run[:, 0], run[::-1, 1])))
                        if not faces:
                            raise ValueError('An error band needs at least two consecutive intervals.')
                        band = PolyCollection(faces, facecolors=[ink], alpha=float(to_rgba(ink)[3]) * 0.22, edgecolors='none', zorder=stem.get_zorder() - 0.1)
                        band._pfe_overlay_owner = 'error-band'
                        ax.add_collection(band, autolim=False)
                        stem._pfe_error_artists.append(band)
                        return
                    markers = {'caps': ('|', '|') if horizontal else ('_', '_'), 'dots': ('o', 'o'), 'triangles': ('<', '>') if horizontal else ('v', '^')}
                    for i, marker in enumerate(markers[style]):
                        if parts:
                            parts[i].set_marker(marker)
                            parts[i].set_visible(True)
                        else:
                            cap = Line2D(*pair[:, i].T, marker=marker, markersize=6, linestyle='none', color=ink, zorder=stem.get_zorder())
                            cap._pfe_overlay_owner = 'error-cap'
                            ax.add_artist(cap)
                            stem._pfe_error_artists.append(cap)
                    return
                raise ValueError('Select an error-bar series.')

            def _color_map(obj, name):
                """Rebuild a palette on a fresh mappable, retaining the data normalization."""
                import re
                from matplotlib import colormaps
                from matplotlib.colors import BoundaryNorm, LinearSegmentedColormap, ListedColormap
                original = obj.get_cmap()
                base = name.removesuffix('_r')
                bins = int(obj.norm.Ncmap) if isinstance(obj.norm, BoundaryNorm) else None
                if bins is not None and (not 1 <= bins <= 65536):
                    raise ValueError('Unsupported BoundaryNorm color count.')
                if base.startswith(('gradient:', 'steps:')):
                    kind, stops = base.split(':', 1)
                    colors = stops.split(',')
                    if not 2 <= len(colors) <= 24 or not all((re.fullmatch('#[0-9a-fA-F]{6}', c) for c in colors)):
                        raise ValueError('Provide 2–24 #RRGGBB colors.')
                    if name.endswith('_r'):
                        colors.reverse()
                    if kind == 'steps':
                        if bins is not None and bins != len(colors):
                            raise ValueError(f'This BoundaryNorm needs {bins} colors or a continuous map.')
                        mapped = ListedColormap(colors, name=name)
                    else:
                        mapped = LinearSegmentedColormap.from_list(name, colors, N=bins or 256)
                elif original.name == name:
                    return original
                elif original.name.removesuffix('_r') == base:
                    mapped = original.reversed(name=name)
                else:
                    mapped = colormaps[name]
                if bins is not None and mapped.N != bins:
                    mapped = mapped.resampled(bins)
                special = {'bad': original.get_bad()}
                for side in ('under', 'over'):
                    color = getattr(original, '_rgba_' + side, None)
                    if color is not None:
                        special[side] = color
                return mapped.with_extremes(**special)

            def _mapped(obj, p):
                if 'cmap' in p:
                    obj.set_cmap(_color_map(obj, p['cmap']))

            def _subdivide_contours(obj, count):
                if not hasattr(obj, '_pfe_level_grid'):
                    raise ValueError('Finer contours require the original field on a grid.')
                old = getattr(obj, '_pfe_extra_contours', None)
                if old is not None:
                    old.remove()
                    del obj._pfe_extra_contours
                obj._pfe_level_density = count
                if count == '1' or not obj.get_visible():
                    return
                levels = np.array(obj.levels, float)
                if len(levels) * int(count) > 2048:
                    raise ValueError('Choose fewer contour intervals.')
                steps = np.arange(1, int(count)) / int(count)
                mid = (levels[:-1, None] + np.diff(levels)[:, None] * steps).ravel()
                ax = obj.axes
                dims = 'xyz' if ax.name == '3d' else 'xy'
                limits = {d: getattr(ax, 'get_' + d + 'lim')() for d in dims}
                extra = ax.contour(*obj._pfe_level_grid, levels=mid, cmap=obj.get_cmap(), norm=obj.norm, linewidths=obj.get_linewidths(), alpha=obj.get_alpha(), zorder=obj.get_zorder())
                extra._pfe_overlay_owner = 'contour-density'
                obj._pfe_extra_contours = extra
                for d, span in limits.items():
                    if getattr(ax, 'get_' + d + 'lim')() != span:
                        getattr(ax, 'set_' + d + 'lim')(*span, auto=None, **{'view_margin': 0} if ax.name == '3d' else {})

            def _surface_options(obj, p):
                if type(obj).__name__ != 'Poly3DCollection':
                    raise ValueError('Select a native 3D surface.')
                style = {k: p[k] for k in ('surfaceMode', 'meshColor', 'meshWidth', 'meshStyle', 'depthSort') if k in p}
                mode = style.get('surfaceMode', 'source')
                if mode == 'mesh':
                    obj.set_facecolor('none')
                    if hasattr(obj, '_segslices') and (not len(obj._facecolor3d)):
                        obj._facecolor3d = np.zeros((1, 4))
                if mode == 'solid':
                    obj.set_edgecolor('none')
                    obj.set_linewidth(0)
                elif mode in ('mesh', 'both') or style.keys() & {'meshColor', 'meshWidth', 'meshStyle'}:
                    edge = obj._edgecolor3d
                    color = edge[0] if not isinstance(edge, str) and len(edge) else '#354d65'
                    width = obj.get_linewidths()
                    obj.set_edgecolor(style.get('meshColor', color))
                    obj.set_linewidth(style.get('meshWidth', float(width[0]) if len(width) and width[0] > 0 else 0.5))
                    if 'meshStyle' in style:
                        obj.set_linestyle(style['meshStyle'])
                    if mode == 'source':
                        style['surfaceMode'] = 'both'
                if 'depthSort' in style:
                    obj.set_zsort(style['depthSort'])
                obj._pfe_surface_style = style

            def _edit_patch(fig, obj, p):
                if p.keys() & {'vectorLength', 'headRatio', 'pivot', 'normalize'}:
                    if not hasattr(obj, '_pfe_vectors'):
                        raise ValueError('Arrow controls require the original XYZ and UVW vectors.')
                    origins, vectors, previous = obj._pfe_vectors
                    spec = {'length': p.get('vectorLength', previous['length']), 'arrow_length_ratio': p.get('headRatio', previous['arrow_length_ratio']), 'pivot': p.get('pivot', previous['pivot']), 'normalize': p.get('normalize', previous['normalize'])}
                    scratch = Figure(layout='none').add_subplot(projection='3d')
                    glyphs = scratch.quiver(*origins.T, *vectors.T, **spec)
                    obj.set_segments(glyphs._segments3d)
                    obj._pfe_vectors = (origins, vectors, spec)
                _mapped(obj, p)
                if isinstance(obj, Collection) and str(p.get('linestyle', '')).lower() == 'none':
                    p = {**p, 'linestyle': 'None', 'linewidth': 0}
                    obj._pfe_no_stroke = True
                if isinstance(obj, Collection) and obj.get_array() is not None and any((key in p for key in ('facecolor', 'edgecolor'))):
                    raise ValueError("Scalar-mapped collections use their linked colorbar's cmap and vmin/vmax")
                _common(obj, p, ('label', 'facecolor', 'edgecolor', 'linewidth', 'linestyle', 'alpha', 'hatch', 'visible', 'zorder', 'rasterized'))
                if 'errorStyle' in p:
                    _error_style(obj, p['errorStyle'])
                if p.keys() & {'surfaceMode', 'meshColor', 'meshWidth', 'meshStyle', 'depthSort'}:
                    _surface_options(obj, p)
                if 'levelDensity' in p:
                    _subdivide_contours(obj, p['levelDensity'])

            def _shift_tick_labels(fig, obj, p):
                """Keep the labels registered with data positions along the measured axis."""
                if obj.axis_name == 'x':
                    dx, dy = (0.0, float(p.get('dy', 0)))
                else:
                    dx, dy = (float(p.get('dx', 0)), 0.0)
                if obj._autolabelpos and obj.label.get_text():
                    renderer = fig._get_renderer()
                    obj._update_ticks()
                    obj._update_label_position(renderer)
                    display = obj.label.get_transform().transform(obj.label.get_position())
                    obj.set_label_coords(*obj.axes.transAxes.inverted().transform(display))
                for tick in obj.get_major_ticks():
                    for text in (tick.label1, tick.label2):
                        _offset_text(fig, text, {'dx': dx, 'dy': dy})
                obj._pfe_offset = (dx, dy)

            def _edit_ticks(fig, obj, p):
                if any((key in p for key in ('step', 'values', 'labels', 'format'))) and (not hasattr(obj, '_pfe_tick_defaults')):
                    obj._pfe_tick_defaults = (obj.get_major_locator(), obj.get_major_formatter())
                kwargs = {out: p[key] for key, out in (('size', 'labelsize'), ('rotation', 'labelrotation'), ('pad', 'pad'), ('length', 'length'), ('width', 'width'), ('direction', 'direction')) if key in p}
                if 'color' in p:
                    ticks = obj.get_major_ticks()
                    sample = ticks[0] if ticks else obj._get_tick(major=True)
                    kwargs['color'] = _retain_color_alpha(sample.tick1line, 'color', p['color'])
                    kwargs['labelcolor'] = _retain_color_alpha(sample.label1, 'color', p['color'])
                if 'side' in p:
                    axis = obj.axis_name
                    low, high = ('bottom', 'top') if axis == 'x' else ('left', 'right')
                    side = p['side']
                    kwargs.update({low: side in (low, 'both'), high: side in (high, 'both'), 'label' + low: side in (low, 'both'), 'label' + high: side in (high, 'both')})
                obj.set_tick_params(which='major', **kwargs)
                if 'values' in p and str(p['values']).strip():
                    parts = [x.strip() for x in str(p['values']).replace('\n', ',').split(',') if x.strip()]
                    if len(parts) > 1000:
                        raise ValueError('Use at most 1000 fixed tick positions')
                    values = [float(x) for x in parts]
                    if not np.all(np.isfinite(values)):
                        raise ValueError('Tick positions must be finite')
                    obj.set_major_locator(FixedLocator(values))
                    obj._pfe_values = str(p['values'])
                elif 'step' in p or 'values' in p:
                    step = float(p.get('step', 0))
                    if step < 0:
                        raise ValueError('Tick step must be nonnegative')
                    lo, hi = obj.get_view_interval()
                    if step and abs(hi - lo) / step > 998:
                        raise ValueError('Tick step would create more than 1000 ticks; increase the step')
                    obj.set_major_locator(MultipleLocator(step) if step else obj._pfe_tick_defaults[0])
                    obj._pfe_values = ''
                    _guard_tick_density(obj, lo, hi)
                if 'labels' in p:
                    labels = str(p['labels']).split('\n')
                    if not isinstance(obj.get_major_locator(), FixedLocator):
                        obj.set_major_locator(FixedLocator(obj.get_majorticklocs()))
                    obj.set_ticklabels(labels)
                    obj._pfe_labels = str(p['labels'])
                if 'format' in p and p['format']:
                    if len(str(p['format'])) > 200:
                        raise ValueError('Tick format must be at most 200 characters')
                    formatter = StrMethodFormatter(str(p['format']))
                    formatter(1, 0)
                    obj.set_major_formatter(formatter)
                elif 'format' in p:
                    obj.set_major_formatter(obj._pfe_tick_defaults[1])
                if 'minor' in p:
                    if p['minor']:
                        if obj.get_scale() == 'log':
                            obj.set_minor_locator(LogLocator(base=getattr(obj._scale, 'base', 10), subs='auto'))
                        elif obj.get_scale() == 'linear':
                            obj.set_minor_locator(AutoMinorLocator())
                        else:
                            obj.set_minor_locator(SymmetricalLogLocator(transform=obj.get_transform(), subs=np.arange(2, 10)))
                    else:
                        obj.set_minor_locator(NullLocator())
                for tick in obj.get_major_ticks():
                    for label in (tick.label1, tick.label2):
                        if 'family' in p:
                            label.set_fontfamily(_families(p['family']))
                        if 'mathfamily' in p:
                            label.set_math_fontfamily(p['mathfamily'])
                        if 'weight' in p:
                            label.set_fontweight(p['weight'])
                if 'dx' in p or 'dy' in p:
                    _shift_tick_labels(fig, obj, p)
                if 'family' in p:
                    obj.get_offset_text().set_fontfamily(_families(p['family']))
                if 'mathfamily' in p:
                    obj.get_offset_text().set_math_fontfamily(p['mathfamily'])
                colorbar = getattr(obj.axes, '_colorbar', None)
                if colorbar is not None:
                    if any((k in p for k in ('step', 'values', 'labels'))):
                        colorbar.locator = obj.get_major_locator()
                    if 'format' in p or 'labels' in p:
                        colorbar.formatter = obj.get_major_formatter()

            def _freeze_layout(fig):
                """Finish automatic layout before honoring explicit manual placement."""
                if fig.get_layout_engine() is not None and (not getattr(fig, '_pfe_layout_frozen', False)):
                    renderer = fig._get_renderer()
                    fig.draw(renderer)
                    fig.set_layout_engine('none')
                    fig._pfe_layout_frozen = True

            def _kind(obj):
                if isinstance(obj, Figure):
                    return 'figure'
                if isinstance(obj, Colorbar):
                    return 'colorbar'
                if isinstance(obj, Axes):
                    return 'axes'
                if isinstance(obj, Axis):
                    return 'ticks'
                if isinstance(obj, Legend):
                    return 'legend'
                if isinstance(obj, Text):
                    return 'text'
                if isinstance(obj, Line2D):
                    return 'line'
                if isinstance(obj, PathCollection):
                    return 'scatter'
                if isinstance(obj, (AxesImage, QuadMesh)):
                    return 'image'
                if isinstance(obj, BarContainer):
                    return 'bar'
                if isinstance(obj, (Patch, Collection)):
                    return 'patch'
                raise TypeError(f'Unsupported artist type: {type(obj).__name__}')

            def _axes(fig):
                axes = [ax for ax in fig.axes if not hasattr(ax, '_colorbar') and _native(ax)]
                for ax in axes:
                    axes.extend((child for child in ax.child_axes if isinstance(child, Axes) and _native(child) and (child not in axes)))
                return axes

            def _legend_handles(ax, implicit=False):
                """Inspect existing keys without asking users to make a mesh legend.

        Matplotlib skips an unhandled QuadMesh and warns even when the actual
        legend was explicitly built from lines alone. Let Matplotlib pick its
        usual handles, including registered custom handlers, without relabeling
        the heatmap or its colorbar.
        """
                import warnings
                with warnings.catch_warnings():
                    warnings.filterwarnings('ignore', '^Legend does not support handles for QuadMesh instances\\.(?:\\nSee: .*)?$', UserWarning)
                    if implicit:
                        from matplotlib.legend import _get_legend_handles
                        return list(_get_legend_handles([ax]))
                    return ax.get_legend_handles_labels()

            def _same_color(a, b):
                try:
                    return bool(np.allclose(to_rgba(a), to_rgba(b), rtol=0, atol=1e-10))
                except (ValueError, TypeError):
                    return False

            def _same_marker(a, b):
                if a is b:
                    return True
                try:
                    return bool(np.array_equal(a, b))
                except (TypeError, ValueError):
                    return False

            def _legend_matches(proxy, source, legend):
                """Match visual sources conservatively; explicit distinct proxies stay authored."""
                if proxy is None:
                    return False
                if isinstance(source, ErrorbarContainer):
                    data_line, caps, bars = source.lines
                    candidates = list(bars) + list(caps) + ([data_line] if data_line is not None else [])
                    return any((_legend_matches(proxy, item, legend) for item in candidates))
                if isinstance(source, BarContainer):
                    source = source.patches[0] if source.patches else None
                if isinstance(proxy, Line2D) and isinstance(source, Line2D):
                    return _same_color(proxy.get_color(), source.get_color()) and _same_marker(proxy.get_marker(), source.get_marker()) and (proxy.get_linestyle() == source.get_linestyle()) and np.isclose(proxy.get_markersize(), source.get_markersize() * legend.markerscale) and _same_color(proxy.get_markerfacecolor(), source.get_markerfacecolor()) and _same_color(proxy.get_markeredgecolor(), source.get_markeredgecolor())
                if isinstance(proxy, Patch) and isinstance(source, Patch):
                    return _same_color(proxy.get_facecolor(), source.get_facecolor()) and _same_color(proxy.get_edgecolor(), source.get_edgecolor()) and (proxy.get_hatch() == source.get_hatch())
                if isinstance(source, Collection):
                    if isinstance(proxy, Collection):
                        for prop in ('facecolors', 'edgecolors'):
                            a, b = (getattr(proxy, 'get_' + prop)(), getattr(source, 'get_' + prop)())
                            if len(a) and len(b) and (not _same_color(a[0], b[0])):
                                return False
                        return True
                    if isinstance(proxy, Patch):
                        face, edge = (source.get_facecolors(), source.get_edgecolors())
                        return (not len(face) or _same_color(proxy.get_facecolor(), face[0])) and (not len(edge) or _same_color(proxy.get_edgecolor(), edge[0]))
                return False

            def _legends(owner):
                """Keep the primary legend at index zero for existing project IDs."""
                if isinstance(owner, Figure):
                    return [lg for lg in owner.legends if _native(lg)]
                main = owner.get_legend()
                return ([main] if main is not None and _native(main) else []) + [child for child in owner.artists if isinstance(child, Legend) and child is not main and _native(child)]

            def _legend_sources(fig):
                pairs = []
                for owner in [fig] + _axes(fig):
                    legends = _legends(owner)
                    if not legends:
                        continue
                    handles, labels = ([], []) if owner is fig else _legend_handles(owner)
                    if owner is fig:
                        for ax in _axes(fig):
                            h, l = _legend_handles(ax)
                            handles.extend(h)
                            labels.extend(l)
                    for legend in legends:
                        used = set()
                        sources = []
                        for proxy, text in zip(legend.legend_handles, legend.get_texts()):
                            candidates = [i for i, handle in enumerate(handles) if i not in used and _legend_matches(proxy, handle, legend)]
                            match = next((i for i in candidates if labels[i] == text.get_text()), candidates[0] if candidates else None)
                            sources.append(handles[match] if match is not None else None)
                            if match is not None:
                                used.add(match)
                        pairs.append((legend, sources))
                return pairs

            def _merge_overlay_spec(original, patch):
                if 'kind' in patch and original.get('kind') != patch['kind']:
                    raise ValueError("An existing overlay's kind cannot be changed")
                merged = {**original, **patch}
                if original.get('kind') == 'pointlabel':
                    if 'text' in patch and 'autoText' not in patch:
                        merged['autoText'] = False
                    if 'dataY' in patch and 'followSample' not in patch and ('sampleSource' in original):
                        merged['followSample'] = False
                for prop in ('color', 'facecolor', 'edgecolor'):
                    old, new = (original.get(prop), patch.get(prop))
                    if isinstance(old, str) and isinstance(new, str) and old.startswith('#') and new.startswith('#') and (len(old) == 9) and (len(new) == 7) and (old[-2:] != '00'):
                        merged[prop] = new + old[-2:]
                return merged

            def _colorbar_axis(bar):
                return bar.ax.yaxis if bar.orientation == 'vertical' else bar.ax.xaxis

            def _figure_lines(fig):
                """Match both add_artist(Line2D) and fig.lines in a stable, shared order."""
                seen = set()
                lines = []
                for obj in (*fig.lines, *fig.artists):
                    if isinstance(obj, Line2D) and obj.axes is None and (not hasattr(obj, 'get_data_3d')) and _native(obj) and (id(obj) not in seen):
                        lines.append(obj)
                        seen.add(id(obj))
                return lines

            def _child(owner, child):
                if child in ('barlabel', 'barticks'):
                    axis = _colorbar_axis(owner)
                    return axis.label if child == 'barlabel' else axis
                fixed = {'title': 'title', 'xlabel': 'xaxis', 'ylabel': 'yaxis', 'zlabel': 'zaxis', 'xticks': 'xaxis', 'yticks': 'yaxis', 'zticks': 'zaxis'}
                if child in fixed:
                    obj = getattr(owner, fixed[child])
                    return obj.label if child in ('xlabel', 'ylabel', 'zlabel') else obj
                if child == 'lefttitle':
                    return owner._left_title
                if child == 'righttitle':
                    return owner._right_title
                groups = {'line': lambda: _figure_lines(owner) if isinstance(owner, Figure) else [x for x in owner.lines if _native(x)], 'scatter': lambda: [x for x in owner.collections if isinstance(x, PathCollection) and _native(x)], 'image': lambda: [x for x in owner.images if _native(x)], 'mesh': lambda: [x for x in owner.collections if isinstance(x, QuadMesh) and _native(x)], 'bar': lambda: [x for x in owner.containers if isinstance(x, BarContainer) and _native(x)], 'patch': lambda: [x for x in owner.patches if not any((x in b.patches for b in owner.containers if isinstance(b, BarContainer))) and _native(x)], 'collection': lambda: [x for x in owner.collections if not isinstance(x, (PathCollection, QuadMesh)) and _native(x)], 'text': lambda: [x for x in owner.texts if _native(x)], 'legend': lambda: _legends(owner)}
                for prefix, get_items in groups.items():
                    if child.startswith(prefix) and child[len(prefix):].isdigit():
                        return get_items()[int(child[len(prefix):])]
                raise KeyError(f'Unrecognized child artist {child!r}')

            def _resolve(fig, key):
                """Resolve semantic gids or structural IDs without retaining original data."""
                if key == 'fig':
                    return fig
                if key.startswith(('gid:', 'new:')):
                    if key.startswith('new:'):
                        return _by_gid(fig, key)
                    gid, separator, child = key[4:].partition('/')
                    owner = _by_gid(fig, unquote(gid))
                    return _child(owner, child) if separator else owner
                parts = key.split(':')
                root = parts[0]
                if root.startswith('cb') and root[2:].isdigit():
                    bar = [ax._colorbar for ax in fig.axes if hasattr(ax, '_colorbar')][int(root[2:])]
                    return bar if len(parts) == 1 else _child(bar, parts[-1])
                owner = fig if root == 'fig' else _axes(fig)[int(root[2:])]
                if len(parts) == 1:
                    return owner
                return _child(owner, parts[-1])

            def _panel(fig, name):
                if not isinstance(name, str):
                    raise ValueError('A data overlay requires a panel axes ID')
                obj = _resolve(fig, name)
                if not isinstance(obj, Axes) or hasattr(obj, '_colorbar'):
                    raise ValueError('A data overlay requires a plotting axes')
                return obj

            def _remove_overlay(fig, previous):
                p = previous._pfe_new_props
                axes = fig.findobj(lambda item: isinstance(item, Axes))
                containers = [fig.texts, fig.artists] + [items for ax in axes for items in (ax._children, ax.child_axes)]
                for container in containers:
                    if previous in container:
                        previous._remove_method = container.remove
                        break
                previous.remove()

            def _tag_overlay(obj, key, p):
                obj.set_gid(key)
                obj._pfe_new_props = dict(p)
                for child in obj.findobj():
                    child._pfe_overlay_owner = key
                if isinstance(obj, Annotation) and obj.arrow_patch is not None:
                    obj.arrow_patch._pfe_overlay_owner = key
                if 'panel' in p or p.get('kind') in ('vline', 'hline', 'vspan', 'hspan', 'pointlabel', 'scalebar', 'inset'):
                    obj.set_in_layout(False)
                return obj

            def _new(fig, key, p):
                previous_items = fig.findobj(lambda item: item.get_gid() == key)
                for previous in previous_items:
                    if not hasattr(previous, '_pfe_new_props'):
                        raise ValueError(f'An authored artist already uses gid {key!r}')
                    p = _merge_overlay_spec(previous._pfe_new_props, p)
                for previous in previous_items:
                    _remove_overlay(fig, previous)
                kind = p.get('kind')
                x, y = (float(p.get('x', 0.5)), float(p.get('y', 0.5)))
                w, h = (float(p.get('w', 0.1)), float(p.get('h', 0.1)))
                style = {k: p[k] for k in ('alpha', 'visible', 'zorder') if k in p}
                target, transform = (fig, fig.transFigure)
                if 'panel' in p:
                    target = _panel(fig, p['panel'])
                    transform = target.transAxes
                draw_text = target.text2D if getattr(target, 'name', None) == '3d' else target.text
                obj = draw_text(x, 1 - y, str(p.get('text', 'Text')), transform=transform, ha=p.get('ha', 'left'), va=p.get('va', 'top'), **style)
                if 'panel' in p:
                    obj.set_in_layout(False)
                _edit_text(fig, obj, p)
                obj.set_gid(key)
                obj._pfe_new_props = dict(p, kind=kind, x=x, y=y)
                if kind != 'note':
                    obj._pfe_new_props.update(w=w, h=h)
                return _tag_overlay(obj, key, obj._pfe_new_props)

            def _overlay_specs(fig, specs, refresh_insets=False):
                """Capture inherited specs before replacing any parent inset."""
                specs = dict(specs)
                inherited = fig.findobj(lambda obj: hasattr(obj, '_pfe_new_props'))
                if refresh_insets:
                    for item in inherited:
                        if item._pfe_new_props.get('kind') == 'inset':
                            specs.setdefault(item.get_gid(), {})
                while True:
                    before = len(specs)
                    for item in inherited:
                        if item._pfe_new_props.get('panel') in specs:
                            specs.setdefault(item.get_gid(), {})
                    if len(specs) == before:
                        break
                merged = {}
                for key, p in specs.items():
                    matches = fig.findobj(lambda item: item.get_gid() == key)
                    if len(matches) > 1:
                        raise ValueError(f'Overlay gid {key!r} is not unique')
                    if matches:
                        if not hasattr(matches[0], '_pfe_new_props'):
                            raise ValueError(f'An authored artist already uses gid {key!r}')
                        p = _merge_overlay_spec(matches[0]._pfe_new_props, p)
                    merged[key] = p
                ordered, done, visiting = ([], set(), set())

                def visit(key):
                    if key in done:
                        return
                    if key in visiting:
                        raise ValueError('Overlay panel references contain a cycle')
                    visiting.add(key)
                    parent = merged[key].get('panel')
                    if parent in merged:
                        visit(parent)
                    visiting.remove(key)
                    done.add(key)
                    ordered.append((key, merged[key]))
                for key in sorted(merged):
                    visit(key)
                return ordered

            def _new_overlays(fig, specs, refresh_insets=False):
                for key, p in _overlay_specs(fig, specs, refresh_insets):
                    _new(fig, key, p)

            def _copy_legend_style(dest, source, p, markerscale):
                if isinstance(dest, Line2D) and isinstance(source, Line2D):
                    props = set(p) & {'color', 'linewidth', 'linestyle', 'marker', 'markersize', 'markerfacecolor', 'markeredgecolor', 'markeredgewidth', 'alpha', 'visible'}
                    if 'color' in props:
                        props.update(('markerfacecolor', 'markeredgecolor'))
                    for prop in props:
                        value = getattr(source, 'get_' + prop)()
                        if prop == 'markersize':
                            value *= markerscale
                        getattr(dest, 'set_' + prop)(value)
                elif isinstance(dest, Patch) and isinstance(source, (Patch, Collection)):
                    for prop in set(p) & {'facecolor', 'edgecolor', 'linewidth', 'linestyle', 'hatch', 'alpha', 'visible'}:
                        value = getattr(source, 'get_' + prop)()
                        if isinstance(source, Collection) and prop in ('facecolor', 'edgecolor', 'linewidth', 'linestyle'):
                            value = value[0] if len(value) else 'none'
                        getattr(dest, 'set_' + prop)(value)
                elif isinstance(dest, PathCollection) and isinstance(source, PathCollection):
                    if 'marker' in p:
                        dest.set_paths(source.get_paths())
                    if 'linewidth' in p:
                        dest.set_linewidth(source.get_linewidths()[:1])
                    if any((key in p for key in ('color', 'cmap', 'vmin', 'vmax'))):
                        source.update_scalarmappable()
                        colors = source.get_facecolors()
                        dest.set_facecolors(colors[:1])
                    if 'edgecolor' in p:
                        dest.set_edgecolors(source.get_edgecolors()[:1])
                    if 'size' in p and len(source.get_sizes()):
                        dest.set_sizes([source.get_sizes()[0] * markerscale ** 2])
                    for prop in set(p) & {'alpha', 'visible'}:
                        getattr(dest, 'set_' + prop)(getattr(source, 'get_' + prop)())
                elif isinstance(dest, Collection) and isinstance(source, Collection):
                    for prop in set(p) & {'color', 'edgecolor', 'facecolor', 'linewidth', 'linestyle', 'alpha', 'visible'}:
                        getattr(dest, 'set_' + prop)(getattr(source, 'get_' + prop)())

            def _sync_legends(pairs, changes, override_labels=()):
                changed = {}
                for obj, props in changes:
                    changed.setdefault(id(obj), {}).update(props)
                for legend, sources in pairs:
                    areas = legend._legend_handle_box.findobj(lambda item: isinstance(item, DrawingArea))
                    for index, (dest, text, source) in enumerate(zip(legend.legend_handles, legend.get_texts(), sources)):
                        if source is None or dest is None:
                            continue
                        p = changed.get(id(source), {})
                        label = source.get_label()
                        if isinstance(source, ErrorbarContainer):
                            data_line, caps, bars = source.lines
                            children = ([data_line] if data_line is not None else []) + list(caps) + list(bars)
                            proxies = areas[index].get_children() if index < len(areas) else [dest]
                            for proxy in proxies:
                                candidates = [item for item in children if isinstance(proxy, type(item))]
                                if isinstance(proxy, Line2D):
                                    exact = [item for item in candidates if _same_marker(item.get_marker(), proxy.get_marker())]
                                    candidates = exact or candidates
                                if candidates:
                                    original = candidates[0]
                                    props = changed.get(id(original), {})
                                    _copy_legend_style(proxy, original, props, legend.markerscale)
                            if data_line is not None and 'label' in changed.get(id(data_line), {}):
                                p = changed[id(data_line)]
                                label = source.get_label()
                        if not p:
                            continue
                        if 'label' in p and legend not in override_labels and label and (not label.startswith('_')):
                            text.set_text(label)
                        if isinstance(source, BarContainer):
                            source = source.patches[0] if source.patches else None
                        _copy_legend_style(dest, source, p, legend.markerscale)

            def _units(ax):
                import re
                found = getattr(ax, '_pyfigedit_units', None)
                if found is not None:
                    return tuple(found)

                def suffix(label):
                    match = re.search('(?:\\(([^()]{1,72})\\)|\\[([^\\[\\]]{1,72})\\])\\s*$', label)
                    return (match.group(1) or match.group(2)).strip() if match else ''
                return (suffix(ax.get_xlabel()), suffix(ax.get_ylabel()))
            import warnings
            try:
                if _units(_by_gid(fig, 'response')) != ('s', 'V'):
                    raise KeyError('gid:response')
                if _kind(_by_gid(fig, 'response')) != 'axes':
                    raise KeyError('gid:response')
                if _by_gid(fig, 'trace_a').axes is not _by_gid(fig, 'response'):
                    raise KeyError('gid:trace_a')
                if _kind(_by_gid(fig, 'trace_a')) != 'line':
                    raise KeyError('gid:trace_a')
                if _by_gid(fig, 'trace_b').axes is not _by_gid(fig, 'response'):
                    raise KeyError('gid:trace_b')
                if _kind(_by_gid(fig, 'trace_b')) != 'line':
                    raise KeyError('gid:trace_b')
                if _by_gid(fig, 'band_a').axes is not _by_gid(fig, 'response'):
                    raise KeyError('gid:band_a')
                if _kind(_by_gid(fig, 'band_a')) != 'patch':
                    raise KeyError('gid:band_a')
                if _by_gid(fig, 'band_b').axes is not _by_gid(fig, 'response'):
                    raise KeyError('gid:band_b')
                if _kind(_by_gid(fig, 'band_b')) != 'patch':
                    raise KeyError('gid:band_b')
                if _kind(_by_gid(fig, 'onset')) != 'text':
                    raise KeyError('gid:onset')
            except (IndexError, KeyError, TypeError, AttributeError, ValueError) as changed:
                warnings.warn(f'Figure targets changed. Layout skipped ({changed}). Check panel labels or use unique gids.', stacklevel=2)
                return fig
            legend_sources = _legend_sources(fig)
            legend_changes = []
            overridden_legend_labels = []
            artist = fig
            _edit_figure(fig, artist, {'width': 88.0, 'height': 53.377})
            artist = _by_gid(fig, 'response')
            _edit_axes(fig, artist, {
                'spinecolor': '#222222', 'spinewidth': 0.5, 'gridY': False,
                'gridcolor': '#c6cbd2', 'gridalpha': 0.5, 'gridwidth': 0.35, 'ymin': -0.08,
                'ymax': 1.22,
            })
            artist = _by_gid(fig, 'band_a')
            _edit_patch(fig, artist, {
                'linewidth': 0.5, 'facecolor': '#0072b2', 'edgecolor': '#0072b2',
            })
            legend_changes.append((artist, {
                'linewidth': 0.5, 'facecolor': '#0072b2', 'edgecolor': '#0072b2',
            }))
            artist = _by_gid(fig, 'band_b')
            _edit_patch(fig, artist, {
                'linewidth': 0.5, 'facecolor': '#d55e00', 'edgecolor': '#d55e00',
            })
            legend_changes.append((artist, {
                'linewidth': 0.5, 'facecolor': '#d55e00', 'edgecolor': '#d55e00',
            }))
            artist = _by_gid(fig, 'trace_a')
            _edit_line(fig, artist, {
                'linewidth': 1.0, 'color': '#0072b2', 'markerfacecolor': '#0072b2',
                'markeredgecolor': '#0072b2',
            })
            legend_changes.append((artist, {
                'linewidth': 1.0, 'color': '#0072b2', 'markerfacecolor': '#0072b2',
                'markeredgecolor': '#0072b2',
            }))
            artist = _by_gid(fig, 'trace_b')
            _edit_line(fig, artist, {
                'linewidth': 1.0, 'color': '#d55e00', 'markerfacecolor': '#d55e00',
                'markeredgecolor': '#d55e00', 'linestyle': '--',
            })
            legend_changes.append((artist, {
                'linewidth': 1.0, 'color': '#d55e00', 'markerfacecolor': '#d55e00',
                'markeredgecolor': '#d55e00', 'linestyle': '--',
            }))
            artist = _by_gid(fig, 'response').xaxis
            _edit_ticks(fig, artist, {
                'size': 6.5, 'color': '#222222', 'family': 'Arial', 'pad': 2.0, 'length': 2.5,
                'width': 0.5,
            })
            artist = _by_gid(fig, 'response').yaxis
            _edit_ticks(fig, artist, {
                'size': 6.5, 'color': '#222222', 'family': 'Arial', 'pad': 2.0, 'length': 2.5,
                'width': 0.5,
            })
            artist = _by_gid(fig, 'onset')
            _edit_text(fig, artist, {'size': 7.0, 'family': 'Arial'})
            artist = _by_gid(fig, 'response').title
            _edit_text(fig, artist, {'size': 8.0, 'family': 'Arial'})
            artist = _by_gid(fig, 'response').xaxis.label
            _edit_text(fig, artist, {'size': 7.0, 'family': 'Arial'})
            artist = _by_gid(fig, 'response').yaxis.label
            _edit_text(fig, artist, {'size': 7.0, 'family': 'Arial'})
            artist = _legends(_by_gid(fig, 'response'))[0]
            _edit_legend(fig, artist, {
                'size': 6.5, 'titlesize': 6.5, 'family': 'Arial', 'titlefamily': 'Arial',
            })
            _sync_legends(legend_sources, legend_changes, overridden_legend_labels)
            _new_overlays(fig, {
                'new:panel-a': {
                    'kind': 'note', 'text': '(a)', 'x': 0.02, 'y': 0.035, 'size': 8,
                    'family': 'Arial', 'panel': 'gid:response', 'weight': 'bold',
                    'color': '#222222',
                },
            }, False)
            _freeze_layout(fig)
            artist = _by_gid(fig, 'onset')
            _edit_text(fig, artist, {'dx': -0.12, 'dy': -0.11})
            artist = _legends(_by_gid(fig, 'response'))[0]
            _edit_legend(fig, artist, {'dx': -0.025, 'dy': -0.025})
            return fig
        return make_figure
    _draw_figure = _figure_builder()
    return _draw_figure(database, span)


if __name__ == "__main__":
    fig = make_figure()
    # fig.savefig("figure.pdf")
