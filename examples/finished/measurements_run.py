def make_figure(database='results.sqlite', span=1.0):
    """Plot both sensors. Span scales the width of the illustrative bands."""
    import matplotlib.pyplot as plt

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

        def _guard_tick_density(axis, low, high):
            """Bound fixed-step allocations before a Locator can construct its array."""
            from matplotlib.ticker import MultipleLocator
            for loc in (axis.get_major_locator(), axis.get_minor_locator()):
                if isinstance(loc, MultipleLocator):
                    step = getattr(getattr(loc, '_edge', None), 'step', None)
                    if step and abs(float(high) - float(low)) / step > 998:
                        raise ValueError('Over 1,000 ticks. Narrow the limits or increase spacing.')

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

        def _edit_figure(fig, obj, p):
            if 'width' in p or 'height' in p:
                size = fig.get_size_inches() * 25.4
                fig.set_size_inches(float(p.get('width', size[0])) / 25.4, float(p.get('height', size[1])) / 25.4, forward=False)
            _common(obj, p, ('facecolor',))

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
                obj.set_bbox_to_anchor(base, transform=ScaledTranslation(dx, -dy, fig.transFigure))
                obj._pfe_offset = (dx, dy)

        def _edit_line(fig, obj, p):
            if 'label' in p and obj.axes is not None:
                for group in obj.axes.containers:
                    if isinstance(group, ErrorbarContainer) and group.lines[0] is obj:
                        group.set_label(p['label'])
                        p = {k: v for k, v in p.items() if k != 'label'}
                        break
            _common(obj, p, ('label', 'color', 'linewidth', 'linestyle', 'marker', 'markersize', 'markevery', 'markerfacecolor', 'markeredgecolor', 'alpha', 'visible', 'zorder', 'rasterized'))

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

        def _edit_patch(fig, obj, p):
            _mapped(obj, p)
            if isinstance(obj, Collection) and str(p.get('linestyle', '')).lower() == 'none':
                p = {**p, 'linewidth': 0}
                obj._pfe_no_stroke = True
            if isinstance(obj, Collection) and obj.get_array() is not None and any((key in p for key in ('facecolor', 'edgecolor'))):
                raise ValueError("Scalar-mapped collections use their linked colorbar's cmap and vmin/vmax")
            _common(obj, p, ('label', 'facecolor', 'edgecolor', 'linewidth', 'linestyle', 'alpha', 'hatch', 'visible', 'zorder', 'rasterized'))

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

        def _legend_sources(fig):
            pairs = []
            for owner in [fig] + _axes(fig):
                legends = owner.legends if owner is fig else [owner.get_legend()] if owner.get_legend() else []
                handles, labels = ([], []) if owner is fig else owner.get_legend_handles_labels()
                if owner is fig:
                    for ax in _axes(fig):
                        h, l = ax.get_legend_handles_labels()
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
            obj = target.text(x, 1 - y, str(p.get('text', 'Text')), transform=transform, ha=p.get('ha', 'left'), va=p.get('va', 'top'), **style)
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
                props = set(p) & {'color', 'linewidth', 'linestyle', 'marker', 'markersize', 'markerfacecolor', 'markeredgecolor', 'alpha', 'visible'}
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
        _edit_figure(fig, artist, {'width': 88.0, 'height': 53.37704918032788})
        artist = _by_gid(fig, 'response')
        _edit_axes(fig, artist, {
            'spinecolor': '#222222', 'spinewidth': 0.5, 'gridY': False, 'gridcolor': '#c6cbd2',
            'gridalpha': 0.5, 'gridwidth': 0.35, 'ymin': -0.08, 'ymax': 1.22,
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
        artist = _by_gid(fig, 'response').get_legend()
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
        artist = _by_gid(fig, 'response').get_legend()
        _edit_legend(fig, artist, {'dx': -0.025, 'dy': -0.025})
        return fig
    return apply_pyfigedit(fig)


if __name__ == "__main__":
    fig = make_figure()
    # fig.savefig("figure.pdf")
