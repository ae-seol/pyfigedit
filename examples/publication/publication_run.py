def make_figure(database='results.sqlite', gain=1.0):
    """Change gain and rerun to see how an automatic y range follows the data."""

    def _figure_builder():
        import matplotlib.pyplot as plt

        def make_figure(database='results.sqlite', gain=1.0):
            """Change gain and rerun to see how an automatic y range follows the data."""
            fig = plt.figure(figsize=(180 / 25.4, 84 / 25.4), layout='none', dpi=140)
            signal = fig.add_axes([0.088, 0.183, 0.408, 0.677], label='Spectra')
            image = fig.add_axes([0.593, 0.183, 0.316, 0.677], label='Spatial map')
            scale = fig.add_axes([0.925, 0.183, 0.013, 0.677])
            signal.set_gid('spectra')
            image.set_gid('map')
            ink = '#202634'
            data = load_results(database)
            for i, (label, color, style) in enumerate([('Site 1', '#245AB4', '-'), ('Site 2', '#CC5928', '--')]):
                series = data['spectra'][str(i + 1)]
                energy, values = (series['x'], series['y'])
                signal.plot(energy, gain * values, label=label, gid='site_' + str(i + 1), color=color, lw=1.35, linestyle=style)
            signal.set(xlim=(1.38, 1.76), xlabel='Photon energy (eV)', ylabel='Intensity (a.u.)')
            signal.set_axisbelow(True)
            signal.spines[['top', 'right']].set_visible(False)
            signal.legend(loc='lower right', bbox_to_anchor=(1.0, 1.035), frameon=False, ncol=2, handlelength=2.4, borderaxespad=0, fontsize=8, columnspacing=1.6)
            field = data['map']['field']['values']
            field_map = image.imshow(field, extent=(-3, 3, -3, 3), origin='lower', cmap='magma', vmin=0, vmax=1, interpolation='nearest', gid='intensity')
            image.set(xlabel='x (µm)', ylabel='y (µm)', xticks=[-2, 0, 2], yticks=[-2, 0, 2])
            bar = fig.colorbar(field_map, cax=scale, ticks=[0, 0.25, 0.5, 0.75, 1])
            bar.outline.set_linewidth(0.55)
            for ax in (signal, image, scale):
                ax.tick_params(labelsize=7.6, colors=ink, length=3, width=0.65)
                for spine in ax.spines.values():
                    spine.set_linewidth(0.7)
                    spine.set_color(ink)
                for axis in (ax.xaxis, ax.yaxis):
                    axis.label.set(size=8.5, color=ink)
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
            from matplotlib.container import BarContainer
            from matplotlib.figure import Figure
            from matplotlib.image import AxesImage
            from matplotlib.legend import Legend
            from matplotlib.lines import Line2D
            from matplotlib.patches import Patch, FancyArrowPatch, Rectangle, Ellipse
            from matplotlib.text import Text, Annotation
            from matplotlib.transforms import ScaledTranslation
            from matplotlib.ticker import MultipleLocator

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
                            bars = [bar.get_bbox().extents for bar in container.patches if supported(bar)]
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

            def _native(obj):
                return not hasattr(obj, '_pfe_new_props') and (not hasattr(obj, '_pfe_overlay_owner'))

            def _axes(fig):
                axes = [ax for ax in fig.axes if not hasattr(ax, '_colorbar') and _native(ax)]
                for ax in axes:
                    axes.extend((child for child in ax.child_axes if isinstance(child, Axes) and _native(child) and (child not in axes)))
                return axes

            def _by_gid(fig, gid):
                matches = fig.findobj(lambda item: item.get_gid() == gid and (_native(item) or hasattr(item, '_pfe_new_props')))
                matches.extend((c for ax in fig.axes for c in ax.containers if getattr(c, '_pyfigedit_gid', None) == gid))
                if len(matches) != 1:
                    raise KeyError(f'Artist gid {gid!r} is missing or is not unique')
                return getattr(matches[0], '_colorbar', matches[0])

            def _colorbar_axis(bar):
                return bar.ax.yaxis if bar.orientation == 'vertical' else bar.ax.xaxis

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
                groups = {'line': lambda: [x for x in owner.lines if _native(x)], 'scatter': lambda: [x for x in owner.collections if isinstance(x, PathCollection) and _native(x)], 'image': lambda: [x for x in owner.images if _native(x)], 'mesh': lambda: [x for x in owner.collections if isinstance(x, QuadMesh) and _native(x)], 'bar': lambda: [x for x in owner.containers if isinstance(x, BarContainer) and _native(x)], 'patch': lambda: [x for x in owner.patches if not any((x in b.patches for b in owner.containers if isinstance(b, BarContainer))) and _native(x)], 'collection': lambda: [x for x in owner.collections if not isinstance(x, (PathCollection, QuadMesh)) and _native(x)], 'text': lambda: [x for x in owner.texts if _native(x)], 'legend': lambda: list(owner.legends) if isinstance(owner, Figure) else [owner.get_legend()] if owner.get_legend() is not None else []}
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

            def _apply_fits(fig, specs):
                for mode in ('data', 'window'):
                    for key, p in sorted(specs.items()):
                        obj = _resolve(fig, key)
                        if not isinstance(obj, Axes):
                            raise ValueError('Range fits require a plotting axes')
                        if obj.name == '3d' or p.get('surface') or hasattr(obj, '_pfe_surface_axes'):
                            continue
                        for dimension in ('x', 'y'):
                            if p.get(dimension + 'fit') == mode:
                                low, high = _fit_view(obj, dimension, mode, float(p.get(dimension + 'margin', 0.05)))
                                _preserve_explicit_limits(obj, {dimension + 'min': low, dimension + 'max': high})
                                getattr(obj, 'set_' + dimension + 'lim')(low, high)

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

            def _style_spatial_grid(view, p):
                """Axes3D generates its grid from each axis' 3D grid specification."""
                for axis in (view.xaxis, view.yaxis, view.zaxis):
                    grid = axis._axinfo['grid']
                    if 'gridcolor' in p or 'gridalpha' in p:
                        alpha = p.get('gridalpha', to_rgba(grid['color'])[3])
                        grid['color'] = to_rgba(p.get('gridcolor', grid['color']), alpha)
                    if 'gridstyle' in p:
                        grid['linestyle'] = p['gridstyle']
                    if 'gridwidth' in p:
                        grid['linewidth'] = p['gridwidth']

            def _edit_axes(fig, obj, p):
                _position(fig, obj, p)
                _common(obj, p, ('visible', 'zorder'))
                _preserve_explicit_limits(obj, p)
                if 'zscale' in p:
                    if obj.name != '3d' or not hasattr(obj, '_get_scaled_limits'):
                        raise ValueError('This plot does not support a Z scale change.')
                    obj.set_zscale(p['zscale'])
                for axis in ('x', 'y'):
                    if axis + 'scale' in p and p[axis + 'scale'] != getattr(obj, 'get_' + axis + 'scale')():
                        getattr(obj, 'set_' + axis + 'scale')(p[axis + 'scale'])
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

            def _families(value):
                return [name.strip() for name in value.split(',') if name.strip()]

            def _annotation_transform(obj, original_coords, dx, dy, renderer):
                return obj._get_xy_transform(renderer, original_coords) + ScaledTranslation(dx, -dy, obj.get_figure().transFigure)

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
                    obj.set_transform(obj._pfe_transform + ScaledTranslation(dx, -dy, fig.transFigure))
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

            def _panel(fig, name):
                if not isinstance(name, str):
                    raise ValueError('A data overlay requires a panel axes ID')
                obj = _resolve(fig, name)
                if not isinstance(obj, Axes) or hasattr(obj, '_colorbar'):
                    raise ValueError('A data overlay requires a plotting axes')
                return obj

            def _format_value(axis, value):
                try:
                    if 'date' in type(axis.get_converter()).__name__.lower():
                        from matplotlib import dates as mdates
                        return mdates.num2date(value, tz=axis.get_units()).strftime('%Y-%m-%d %H:%M:%S').removesuffix(' 00:00:00')
                    if 'category' in type(axis.get_converter()).__module__:
                        return axis.get_major_formatter()(value) or f'{value:.5g}'
                except (ValueError, OverflowError, TypeError):
                    pass
                return f'{value:.5g}'

            def _inset_axis_units(ax, inset):
                """Copy calibrated units and tick machinery without sharing an Axis."""
                import copy
                from matplotlib.category import UnitData
                figure = ax.get_figure(root=False)
                memo = {id(ax): inset, id(figure): figure, id(ax.xaxis): inset.xaxis, id(ax.yaxis): inset.yaxis}
                root = ax.get_figure(root=True)
                memo[id(root)] = root
                for source, target in ((ax.xaxis, inset.xaxis), (ax.yaxis, inset.yaxis)):
                    converter = source.get_converter()
                    if converter is not None:
                        target.set_converter(copy.deepcopy(converter, memo))
                    units = source.get_units()
                    if type(units) is UnitData and id(units) not in memo:
                        categories = UnitData(list(units._mapping))
                        memo[id(units)] = categories
                        memo[id(units._mapping)] = categories._mapping
                    target.set_units(copy.deepcopy(units, memo))
                    for kind in ('major', 'minor'):
                        locator = copy.deepcopy(getattr(source, 'get_' + kind + '_locator')(), memo)
                        formatter = copy.deepcopy(getattr(source, 'get_' + kind + '_formatter')(), memo)
                        getattr(target, 'set_' + kind + '_locator')(locator)
                        getattr(target, 'set_' + kind + '_formatter')(formatter)
                    for name in ('isDefault_majloc', 'isDefault_majfmt', 'isDefault_minloc', 'isDefault_minfmt'):
                        setattr(target, name, getattr(source, name))

            def _inset_copy_artist(item, ax, inset):
                import copy
                from matplotlib.collections import Collection
                from matplotlib.image import AxesImage
                from matplotlib.lines import Line2D
                from matplotlib.patches import Patch
                figure = ax.get_figure(root=False)
                memo = {id(ax): inset, id(figure): figure, id(ax.transData): inset.transData, id(ax.transAxes): inset.transAxes, id(ax.transLimits): inset.transLimits, id(ax.transScale): inset.transScale, id(ax.bbox): inset.bbox, id(ax.patch): inset.patch, id(ax.xaxis): inset.xaxis, id(ax.yaxis): inset.yaxis, id(ax.get_xaxis_transform()): inset.get_xaxis_transform(), id(ax.get_yaxis_transform()): inset.get_yaxis_transform()}
                root = ax.get_figure(root=True)
                memo[id(root)] = root
                duplicate = copy.deepcopy(item, memo)
                duplicate._remove_method = None
                duplicate.set_gid(None)
                duplicate._picker = None
                duplicate._pfe_inset_data = True
                duplicate._pfe_inset_copy = True
                if hasattr(duplicate, '_colorizer'):
                    from matplotlib.cbook import CallbackRegistry
                    duplicate._colorizer.callbacks = CallbackRegistry(signals=['changed'])
                    duplicate.callbacks = CallbackRegistry(signals=['changed'])
                    duplicate.set_norm(copy.deepcopy(item.norm))
                    duplicate._id_colorizer = duplicate._colorizer.callbacks.connect('changed', duplicate.changed)
                    duplicate.colorbar = None
                    duplicate.changed()
                if isinstance(duplicate, Line2D):
                    duplicate.set_data(copy.deepcopy(item.get_xdata(orig=True)), copy.deepcopy(item.get_ydata(orig=True)))
                    inset.add_line(duplicate)
                elif isinstance(duplicate, Collection):
                    inset.add_collection(duplicate, autolim=False)
                elif isinstance(duplicate, AxesImage):
                    inset.add_image(duplicate)
                elif isinstance(duplicate, Patch):
                    inset.add_patch(duplicate)
                else:
                    raise ValueError('Unsupported zoom inset artist: ' + type(item).__name__)
                return duplicate

            def _inset_sources(ax):
                import warnings
                from matplotlib.collections import LineCollection, PathCollection, PolyCollection, QuadMesh
                from matplotlib.image import AxesImage
                from matplotlib.lines import Line2D
                from matplotlib.patches import Patch
                own = getattr(ax, '_pfe_overlay_owner', None)
                result = []
                for item in list(ax.lines) + list(ax.collections) + list(ax.images) + list(ax.patches):
                    owner = getattr(item, '_pfe_overlay_owner', None)
                    if owner is not None and (not (owner == own and getattr(item, '_pfe_inset_data', False))):
                        continue
                    if not isinstance(item, (Line2D, LineCollection, PathCollection, PolyCollection, QuadMesh, AxesImage, Patch)):
                        raise ValueError('Zoom inset does not support plotted artist ' + type(item).__name__ + '. Supported: lines, fills, scatter, images, meshes and patches.')
                    result.append(item)
                omitted = [item for item in list(ax.artists) + list(ax.texts) if getattr(item, '_pfe_overlay_owner', None) is None]
                if omitted:
                    names = ', '.join(sorted({type(item).__name__ for item in omitted}))
                    warnings.warn('Zoom inset omits source annotations or auxiliary artists: ' + names + '.', UserWarning, stacklevel=2)
                return result

            def _remove_inset_group(inset):
                for item in getattr(inset, '_pfe_inset_auxiliaries', ()):
                    parent = item.axes
                    if parent is not None and item in parent._children:
                        item._remove_method = parent._children.remove
                        item.remove()
                parent = getattr(inset, '_pfe_inset_parent', None)
                if parent is not None and inset in parent.child_axes:
                    inset._remove_method = parent.child_axes.remove
                    inset.remove()

            def _tag_inset(inset, key):
                for item in inset.findobj():
                    item._pfe_overlay_owner = key
                inset._pfe_overlay_owner = key

            def _make_inset(ax, props, key=None):
                """Return a grouped, native 2D inset attached to ``ax.transAxes``.

        x/y/w/h are parent-panel fractions, with y measured from the top. ROI bounds
        inherit the parent's inversion and scale (including log base/symlog config).
        Reusing a key replaces its previous child Axes and zoom decorations. Visible
        source data is freshly copied on every call; unsupported plotted collections
        raise a diagnostic rather than silently producing an incomplete inset.
        """
                import copy
                import math
                import numpy as np
                from matplotlib.axes import Axes
                from matplotlib.colors import to_rgba
                from matplotlib.patches import ConnectionPatch, Rectangle
                from matplotlib.transforms import BboxTransformTo
                if getattr(ax, 'name', None) != 'rectilinear' or hasattr(ax, 'zaxis'):
                    raise ValueError('Zoom insets support native 2D rectilinear Matplotlib panels only.')
                key = key or props.get('id') or 'new:inset'
                if getattr(ax, '_pfe_overlay_owner', None) == key:
                    raise ValueError('An inset cannot use its own overlay key as its parent.')
                p = dict(props, kind='inset')
                x, y, width, height = (float(p.get(name, value)) for name, value in (('x', 0.58), ('y', 0.08), ('w', 0.36), ('h', 0.36)))
                if not all((math.isfinite(value) for value in (x, y, width, height))) or min(width, height) <= 0:
                    raise ValueError('Inset x/y must be finite and width/height must be positive finite fractions.')
                ticksize = float(p.get('size', 7))
                linewidth = float(p.get('linewidth', 0.8))
                zorder = float(p.get('zorder', 5))
                if not all((math.isfinite(value) for value in (ticksize, linewidth, zorder))) or min(ticksize, linewidth) < 0:
                    raise ValueError('Inset tick size, linewidth and zorder must be finite; sizes cannot be negative.')
                color = p.get('color', '#333333')
                facecolor = p.get('facecolor', ax.get_facecolor())
                to_rgba(color)
                to_rgba(facecolor)
                limits = []
                for axis_name in ('x', 'y'):
                    parent_limits = getattr(ax, 'get_' + axis_name + 'lim')()
                    low = float(p.get(axis_name + 'min', min(parent_limits)))
                    high = float(p.get(axis_name + 'max', max(parent_limits)))
                    if not math.isfinite(low) or not math.isfinite(high) or low == high:
                        raise ValueError('Inset ROI requires finite, distinct ' + axis_name + ' bounds.')
                    low, high = sorted((low, high))
                    scale = getattr(ax, 'get_' + axis_name + 'scale')()
                    if scale == 'log' and low <= 0:
                        raise ValueError('Inset logarithmic ' + axis_name + ' bounds must be positive.')
                    if scale == 'logit' and (not 0 < low < high < 1):
                        raise ValueError('Inset logit ' + axis_name + ' bounds must lie between zero and one.')
                    _guard_tick_density(getattr(ax, axis_name + 'axis'), low, high)
                    limits.append((low, high))
                sources = _inset_sources(ax)
                figure = ax.get_figure(root=True)
                previous = figure.findobj(lambda item: item.get_gid() == key)
                for item in previous:
                    if not isinstance(item, Axes) or getattr(item, '_pfe_overlay_owner', None) != key or getattr(item, '_pfe_new_props', {}).get('kind') != 'inset':
                        raise ValueError('An authored artist or another overlay already uses inset key ' + repr(key) + '.')
                    if any((child is ax for child in item.findobj())):
                        raise ValueError('An inset cannot be parented beneath its own generated group.')
                old_auxiliaries = [item for item in figure.findobj() if getattr(item, '_pfe_overlay_owner', None) == key and getattr(item, '_pfe_inset_auxiliary', False)]
                inset = ax.inset_axes([x, 1 - y - height, width, height], transform=ax.transAxes, zorder=zorder, facecolor=facecolor)
                auxiliaries = []
                inset._pfe_inset_auxiliaries = auxiliaries
                inset._pfe_inset_parent = ax
                try:
                    inset.set_in_layout(False)
                    inset.set_xscale(copy.deepcopy(ax.xaxis._scale))
                    inset.set_yscale(copy.deepcopy(ax.yaxis._scale))
                    inset.set_aspect(ax.get_aspect(), adjustable='box', anchor=ax.get_anchor())
                    _inset_axis_units(ax, inset)
                    for item in sources:
                        _inset_copy_artist(item, ax, inset)
                    for axis_name, (low, high) in zip(('x', 'y'), limits):
                        if getattr(ax, axis_name + 'axis').get_inverted() != bool(p.get(axis_name + 'reverse', False)):
                            low, high = (high, low)
                        getattr(inset, 'set_' + axis_name + 'lim')(low, high)
                    inset.set_autoscale_on(False)
                    ticks = bool(p.get('ticks', True))
                    inset.tick_params(axis='both', which='both', labelsize=ticksize, colors=color, bottom=ticks, top=False, left=ticks, right=False, labelbottom=ticks, labelleft=ticks)
                    if not ticks:
                        inset.xaxis.offsetText.set_visible(False)
                        inset.yaxis.offsetText.set_visible(False)
                    for spine in inset.spines.values():
                        spine.set_color(color)
                        spine.set_linewidth(linewidth)
                    (xmin, xmax), (ymin, ymax) = limits
                    roi_transform = BboxTransformTo(inset.viewLim) + ax.transData
                    box = Rectangle((0, 0), 1, 1, transform=roi_transform, fill=False, edgecolor=color, linewidth=linewidth, zorder=zorder - 0.1, clip_on=True)
                    box.set_visible(bool(p.get('visible', True)) and bool(p.get('showBox', True)))
                    ax.add_artist(box)
                    auxiliaries.append(box)
                    parent_box = ax.transData.transform([[xmin, ymin], [xmax, ymax]])
                    parent_box = np.sort(parent_box, axis=0)
                    inset_box = inset.get_window_extent()
                    xside, yside = (p.get('xside', 'auto'), p.get('yside', 'auto'))
                    if xside not in ('auto', 'top', 'bottom') or yside not in ('auto', 'left', 'right'):
                        raise ValueError('Invalid inset tick position.')
                    if ticks:
                        linked = bool(p.get('connectors', True))
                        xtop = xside == 'top' or (xside == 'auto' and linked and (parent_box[1, 1] < inset_box.y0))
                        yright = yside == 'right' or (yside == 'auto' and linked and (parent_box[1, 0] < inset_box.x0))
                        inset.tick_params(axis='x', which='both', bottom=not xtop, top=xtop, labelbottom=not xtop, labeltop=xtop)
                        inset.tick_params(axis='y', which='both', left=not yright, right=yright, labelleft=not yright, labelright=yright)
                        inset.tick_params(axis='both', which='major', length=2.7, pad=2, width=max(0.4, linewidth * 0.85))
                        if hasattr(inset.xaxis, 'set_offset_position'):
                            inset.xaxis.set_offset_position('top' if xtop else 'bottom')
                        inset.yaxis.set_offset_position('right' if yright else 'left')
                        inset.xaxis.offsetText.set_fontsize(ticksize)
                        inset.yaxis.offsetText.set_fontsize(ticksize)
                    left = parent_box[0, 0] < inset_box.x0
                    right = parent_box[1, 0] < inset_box.x1
                    bottom = parent_box[0, 1] < inset_box.y0
                    top = parent_box[1, 1] < inset_box.y1
                    active = (left ^ bottom, left == top, right == bottom, right ^ top)
                    for corner, chosen in zip(((0, 0), (0, 1), (1, 0), (1, 1)), active):
                        parent_corner = tuple((1 - c if p.get(d + 'reverse', False) else c for c, d in zip(corner, 'xy')))
                        line = ConnectionPatch(xyA=corner, coordsA=inset.transAxes, xyB=parent_corner, coordsB=roi_transform, axesA=inset, axesB=ax, arrowstyle='-', shrinkA=0, shrinkB=0, clip_on=False, color=color, linewidth=linewidth, linestyle=p.get('linestyle', '-'), zorder=zorder - 0.2)
                        line.set_visible(bool(p.get('visible', True)) and bool(p.get('connectors', True)) and chosen)
                        ax.add_artist(line)
                        auxiliaries.append(line)
                    visible = bool(p.get('visible', True))
                    inset.set_visible(visible)
                    inset.set_gid(key)
                    inset._pfe_new_props = dict(p, x=x, y=y, w=width, h=height)
                    inset._pfe_inset_parent = ax
                    _tag_inset(inset, key)
                    for item in auxiliaries:
                        item._pfe_overlay_owner = key
                        item._pfe_inset_auxiliary = True
                        item.set_in_layout(False)
                    for child in previous:
                        _remove_inset_group(child)
                    for item in old_auxiliaries:
                        parent = item.axes
                        if parent is not None and item in parent._children:
                            item._remove_method = parent._children.remove
                            item.remove()
                    return inset
                except Exception:
                    _remove_inset_group(inset)
                    raise

            def _remove_inset(ax, key):
                """Remove a generated group, including auxiliaries left by primary removal."""
                for child in list(ax.child_axes):
                    if getattr(child, '_pfe_overlay_owner', None) == key and child.get_gid() == key:
                        _remove_inset_group(child)
                for item in list(ax.get_children()):
                    if getattr(item, '_pfe_overlay_owner', None) == key and getattr(item, '_pfe_inset_auxiliary', False) and (item._remove_method is not None):
                        item.remove()

            def _remove_overlay(fig, previous):
                p = previous._pfe_new_props
                if p.get('kind') == 'inset':
                    _remove_inset(previous._pfe_inset_parent, previous.get_gid())
                    return
                axes = fig.findobj(lambda item: isinstance(item, Axes))
                containers = [fig.texts, fig.artists] + [items for ax in axes for items in (ax._children, ax.child_axes)]
                for container in containers:
                    if previous in container:
                        previous._remove_method = container.remove
                        break
                previous.remove()

            def _require_data_value(ax, axis, value):
                value = float(value)
                if not np.isfinite(value):
                    raise ValueError('Overlay data coordinates must be finite')
                if getattr(ax, 'get_' + axis + 'scale')() == 'log' and value <= 0:
                    raise ValueError('Overlay data coordinates on a log axis must be positive')
                if getattr(ax, 'get_' + axis + 'scale')() == 'logit' and (not 0 < value < 1):
                    raise ValueError('Overlay coordinates on a logit axis must lie between zero and one')
                return value

            def _sample_at_x(ax, source, x):
                """Look up a unique, finite measured point. No interpolation or nearest-x substitution."""
                import numpy as np
                from matplotlib.collections import PathCollection
                kind, by, key = source.split(':', 2)
                if kind not in ('line', 'scatter') or by not in ('gid', 'label') or (not key) or (by == 'label' and key.startswith('_')):
                    raise ValueError('Invalid sample series ID.')
                if 'category' in type(ax.xaxis.get_converter()).__module__:
                    raise ValueError('Cannot link samples on a categorical X axis.')
                sources = []
                for obj in ax.lines if kind == 'line' else ax.collections:
                    if hasattr(obj, '_pfe_overlay_owner') and (not getattr(obj, '_pfe_inset_copy', False)):
                        continue
                    if getattr(obj, 'get_' + by)() != key:
                        continue
                    if kind == 'line' and obj.get_transform() is ax.transData:
                        sources.append(obj.get_xydata())
                    if kind == 'scatter' and isinstance(obj, PathCollection) and (obj.get_offset_transform() is ax.transData):
                        sources.append(obj.get_offsets())
                if len(sources) != 1:
                    raise ValueError('No unique matching series.')
                data = np.ma.asarray(sources[0], dtype=float).filled(np.nan)
                rows = data[data[:, 0] == x]
                if len(rows) != 1 or not np.isfinite(rows[0, 1]):
                    raise ValueError(f'No unique valid sample at X={x:.12g}.')
                return float(rows[0, 1])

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

            def _publication_overlay(fig, key, p, previous):
                kind = p['kind']
                ax = _panel(fig, p.get('panel'))
                if kind == 'inset':
                    return _make_inset(ax, p, key)
                if ax.name != 'rectilinear':
                    raise ValueError('Publication data overlays require rectilinear axes')
                style = {k: p[k] for k in ('alpha', 'visible', 'zorder') if k in p}
                p = dict(p)
                if kind in ('vline', 'hline', 'vspan', 'hspan'):
                    axis = 'x' if kind.startswith('v') else 'y'
                    transform = ax.get_xaxis_transform() if axis == 'x' else ax.get_yaxis_transform()
                    stroke = dict(linewidth=p.get('linewidth', 1), linestyle=p.get('linestyle', '-'), **style)
                    if kind.endswith('line'):
                        value = _require_data_value(ax, axis, p['value'])
                        p['value'] = value
                        obj = Line2D([value, value] if axis == 'x' else [0, 1], [0, 1] if axis == 'x' else [value, value], transform=transform, color=p.get('color', '#333333'), **stroke)
                    else:
                        start = _require_data_value(ax, axis, p['start'])
                        end = _require_data_value(ax, axis, p['end'])
                        if start == end:
                            raise ValueError('A span requires distinct start and end values')
                        p.update(start=start, end=end)
                        obj = Rectangle((start, 0) if axis == 'x' else (0, start), end - start if axis == 'x' else 1, 1 if axis == 'x' else end - start, transform=transform, facecolor=p.get('facecolor', '#b8cee8'), edgecolor=p.get('edgecolor', 'none'), **stroke)
                elif kind == 'pointlabel':
                    x = _require_data_value(ax, 'x', p['dataX'])
                    warning = ''
                    if p.get('followSample', False):
                        try:
                            y = _require_data_value(ax, 'y', _sample_at_x(ax, p.get('sampleSource', ''), x))
                        except ValueError as exc:
                            import warnings
                            warning = f'Point annotation hidden. {exc} Check series name and X.'
                            if p.get('visible', True):
                                warnings.warn(warning, UserWarning, stacklevel=2)
                            y = float(p['dataY'])
                    else:
                        y = _require_data_value(ax, 'y', p['dataY'])
                    if p.get('autoText', False):
                        p['text'] = f'({_format_value(ax.xaxis, x)}, {_format_value(ax.yaxis, y)})'
                    arrow = dict(arrowstyle='->', color=p.get('color', '#222222'), **{k: p[k] for k in ('alpha',) if k in p}) if p.get('arrow', False) else None
                    obj = Annotation(str(p.get('text', 'Label')), (x, y), xytext=(x, y), xycoords='data', textcoords='data', arrowprops=arrow, ha=p.get('ha', 'left'), va=p.get('va', 'bottom'), **style)
                    _edit_text(fig, obj, p)
                    if warning:
                        obj.set_visible(False)
                        if p.get('visible', True):
                            obj._pfe_sample_warning = warning
                    p.update(dataX=x, dataY=y, dx=float(p.get('dx', 0)), dy=float(p.get('dy', 0)), arrow=bool(p.get('arrow', False)))
                elif kind == 'scalebar':
                    from matplotlib.font_manager import FontProperties
                    from mpl_toolkits.axes_grid1.anchored_artists import AnchoredSizeBar
                    orientation = p.get('orientation', 'x')
                    if orientation not in ('x', 'y'):
                        raise ValueError('Scale bar orientation must be x or y')
                    axis = getattr(ax, orientation + 'axis')
                    converter = axis.get_converter()
                    is_sequence = type(converter).__module__.startswith(('matplotlib.category', 'matplotlib.dates')) or 'date' in type(converter).__name__.lower()
                    if axis.get_scale() != 'linear' or not axis.get_transform().is_affine or is_sequence:
                        raise ValueError('A scale bar requires a linear numeric axis; no nonlinear calibration is inferred')
                    length = float(p['length'])
                    if not np.isfinite(length) or length <= 0:
                        raise ValueError('Scale bar length must be a positive data distance')
                    x, y = (float(p.get('x', 0.1)), float(p.get('y', 0.9)))
                    dx, dy = (float(p.get('dx', 0)), float(p.get('dy', 0)))
                    font = FontProperties(size=p.get('size', 10), family=_families(p.get('family', 'sans-serif')), math_fontfamily=p.get('mathfamily'), weight=p.get('weight', 'normal'))
                    label = str(p.get('text') or '{length}').replace('{length}', f'{length:g}')
                    obj = AnchoredSizeBar(ax.transData, length if orientation == 'x' else 0, label, 'upper left', size_vertical=length if orientation == 'y' else 0, pad=0, borderpad=0, frameon=False, color=p.get('color', '#222222'), fontproperties=font, bbox_to_anchor=(x, 1 - y), bbox_transform=ax.transAxes + ScaledTranslation(dx, -dy, fig.transFigure))
                    obj.txt_label.set_visible(p.get('showLabel', True))
                    for patch in obj.size_bar.get_children():
                        patch.set_linewidth(p.get('linewidth', 1.5))
                        if 'alpha' in p:
                            patch.set_alpha(p['alpha'])
                    if 'alpha' in p:
                        obj.txt_label._text.set_alpha(p['alpha'])
                        obj.set_alpha(p['alpha'])
                    _common(obj, p, ('visible', 'zorder'))
                    p.update(length=length, orientation=orientation, x=x, y=y, dx=dx, dy=dy, text=str(p.get('text') or ''))
                else:
                    raise ValueError(f'Unknown publication overlay kind {kind!r}')
                for item in previous:
                    _remove_overlay(fig, item)
                ax.add_artist(obj)
                return _tag_overlay(obj, key, p)

            def _new(fig, key, p):
                previous_items = fig.findobj(lambda item: item.get_gid() == key)
                for previous in previous_items:
                    if not hasattr(previous, '_pfe_new_props'):
                        raise ValueError(f'An authored artist already uses gid {key!r}')
                    p = _merge_overlay_spec(previous._pfe_new_props, p)
                if p.get('kind') in ('vline', 'hline', 'vspan', 'hspan', 'pointlabel', 'scalebar', 'inset'):
                    return _publication_overlay(fig, key, p, previous_items)
                for previous in previous_items:
                    _remove_overlay(fig, previous)
                kind = p.get('kind')
                x, y = (float(p.get('x', 0.5)), float(p.get('y', 0.5)))
                w, h = (float(p.get('w', 0.1)), float(p.get('h', 0.1)))
                style = {k: p[k] for k in ('alpha', 'visible', 'zorder') if k in p}
                if kind == 'panel':
                    obj = fig._pyfigedit_place(fig, key, p)
                elif kind == 'note':
                    target, transform = (fig, fig.transFigure)
                    if 'panel' in p:
                        target = _panel(fig, p['panel'])
                        transform = target.transAxes
                    obj = target.text(x, 1 - y, str(p.get('text', 'Text')), transform=transform, ha=p.get('ha', 'left'), va=p.get('va', 'top'), **style)
                    if 'panel' in p:
                        obj.set_in_layout(False)
                    _edit_text(fig, obj, p)
                else:
                    style.update({'linewidth': p.get('linewidth', 1.5), 'linestyle': p.get('linestyle', '-'), 'edgecolor': p.get('color', '#000000'), 'facecolor': p.get('facecolor', 'none')})
                    if kind in ('arrow', 'segment'):
                        obj = FancyArrowPatch((x, 1 - y), (x + w, 1 - y - h), arrowstyle='->' if kind == 'arrow' else '-', mutation_scale=12, shrinkA=0, shrinkB=0, transform=fig.transFigure, **style)
                    elif kind == 'rect':
                        obj = Rectangle((min(x, x + w), 1 - max(y, y + h)), abs(w), abs(h), transform=fig.transFigure, **style)
                    elif kind == 'ellipse':
                        obj = Ellipse((x + w / 2, 1 - y - h / 2), abs(w), abs(h), transform=fig.transFigure, **style)
                    else:
                        raise ValueError(f'Unknown new element kind: {kind!r}')
                    fig.add_artist(obj)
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
                if _units(_by_gid(fig, 'spectra')) != ('eV', 'a.u.'):
                    raise KeyError('gid:spectra')
                if _kind(_by_gid(fig, 'spectra')) != 'axes':
                    raise KeyError('gid:spectra')
                if _units(_by_gid(fig, 'map')) != ('µm', 'µm'):
                    raise KeyError('gid:map')
                if _kind(_by_gid(fig, 'map')) != 'axes':
                    raise KeyError('gid:map')
            except (IndexError, KeyError, TypeError, AttributeError, ValueError) as changed:
                warnings.warn(f'Figure targets changed. Layout skipped ({changed}). Check panel labels or use unique gids.', stacklevel=2)
                return fig
            overridden_legend_labels = []
            artist = _by_gid(fig, 'spectra')
            _edit_axes(fig, artist, {
                'xmin': 1.4, 'xmax': 1.72, 'yfit': 'window', 'ymargin': 0.072,
            })
            _apply_fits(fig, {
                'gid:spectra': {'xmin': 1.4, 'xmax': 1.72, 'yfit': 'window', 'ymargin': 0.072},
            })
            _new_overlays(fig, {
                'new:label-a': {
                    'kind': 'note', 'x': 0, 'y': 0, 'size': 10, 'weight': 'bold',
                    'family': 'DejaVu Sans', 'style': 'normal', 'ha': 'left', 'va': 'center',
                    'color': '#151A24', 'zorder': 15, 'visible': True, 'alpha': 1,
                    'rotation': 0, 'dy': -0.075, 'text': '(a)', 'panel': 'gid:spectra',
                    'dx': -0.07,
                },
                'new:label-b': {
                    'kind': 'note', 'x': 0, 'y': 0, 'size': 10, 'weight': 'bold',
                    'family': 'DejaVu Sans', 'style': 'normal', 'ha': 'left', 'va': 'center',
                    'color': '#151A24', 'zorder': 15, 'visible': True, 'alpha': 1,
                    'rotation': 0, 'dy': -0.075, 'text': '(b)', 'panel': 'gid:map',
                    'dx': -0.066,
                },
                'new:energy-band': {
                    'kind': 'vspan', 'panel': 'gid:spectra', 'start': 1.481, 'end': 1.524,
                    'facecolor': '#3882C0', 'edgecolor': 'none', 'linewidth': 0,
                    'linestyle': '-', 'alpha': 0.1, 'zorder': 0.7, 'visible': True,
                },
                'new:energy-line': {
                    'kind': 'vline', 'panel': 'gid:spectra', 'value': 1.506, 'linewidth': 0.75,
                    'linestyle': ':', 'color': '#5A6982', 'alpha': 0.9, 'zorder': 1.45,
                    'visible': True,
                },
                'new:detail': {
                    'kind': 'inset', 'panel': 'gid:spectra', 'x': 0.58, 'y': 0.103, 'w': 0.392,
                    'h': 0.366, 'xmin': 1.614, 'xmax': 1.692, 'ymin': 0.012, 'ymax': 0.24,
                    'ticks': True, 'size': 6.6, 'showBox': True, 'connectors': True,
                    'color': '#3E4F68', 'facecolor': '#FFFFFF', 'linewidth': 0.6,
                    'linestyle': '--', 'zorder': 11, 'visible': True,
                },
                'new:length': {
                    'kind': 'scalebar', 'panel': 'gid:map', 'orientation': 'x', 'length': 2,
                    'text': '{length} µm', 'x': 0.077, 'y': 0.846, 'dx': 0, 'dy': 0, 'size': 8,
                    'family': 'DejaVu Sans', 'weight': 'normal', 'linewidth': 2.2,
                    'color': '#FFFFFF', 'alpha': 1, 'zorder': 11, 'visible': True,
                },
            }, False)
            return fig
        return make_figure
    _draw_figure = _figure_builder()
    return _draw_figure(database, gain)


if __name__ == "__main__":
    fig = make_figure()
    # fig.savefig("figure.pdf")
