def make_figure(database='results.sqlite', gain=1.0):
    """Compare two simulated responses, with a common calibrated colour range."""
    import numpy as np
    from matplotlib import pyplot as plt
    from matplotlib.colors import Normalize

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
    fig = plt.figure(figsize=(180 / 25.4, 77 / 25.4), layout='none', dpi=144)
    a = fig.add_axes([0.09, 0.195, 0.351, 0.66], label='Condition A')
    b = fig.add_axes([0.503, 0.195, 0.351, 0.66], label='Condition B', sharex=a, sharey=a)
    b.tick_params(labelleft=False)
    cax = fig.add_axes([0.88, 0.195, 0.014, 0.66])
    data = load_results(database)
    signals = [data['panel_1']['response']['values'], gain * data['panel_2']['response']['values']]
    maximum = max((float(np.max(np.abs(s))) for s in signals))
    norm = Normalize(vmin=-maximum, vmax=maximum)
    for i, (ax, values) in enumerate(zip((a, b), signals)):
        ax.set_gid('panel_' + str(i + 1))
        image = ax.imshow(values, extent=(-0.3, 2.1, 1.72, 1.92), origin='lower', interpolation='nearest', cmap='RdBu_r', norm=norm, aspect='auto', gid='response_' + str(i + 1))
        ax.set_title(ax.get_label(), fontsize=9, loc='left', color='#192535', pad=10)
        ax.set(xlabel='Delay (ps)', xlim=(-0.25, 2), xticks=np.arange(0, 2.1, 0.5))
        ax.set_yticks(np.arange(1.72, 1.921, 0.04))
        ax.tick_params(labelsize=7.8, length=3, width=0.7, colors='#202938')
        ax.xaxis.label.set(size=8.5, color='#202938')
        for spine in ax.spines.values():
            spine.set_linewidth(0.68)
    a.set_ylabel('Photon energy (eV)', size=8.5, color='#202938')
    scale = fig.colorbar(image, cax=cax)
    scale.set_label('ΔA (mOD)', size=8.5, color='#202938')
    scale.ax.tick_params(labelsize=7.8, length=3, width=0.7, colors='#202938')
    scale.outline.set_linewidth(0.65)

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
        from matplotlib.patches import Patch, Rectangle
        from matplotlib.offsetbox import DrawingArea
        from matplotlib.text import Text, Annotation
        from matplotlib.transforms import ScaledTranslation
        from matplotlib.ticker import AutoLocator, LogLocator, SymmetricalLogLocator, MultipleLocator

        def _native(obj):
            return not hasattr(obj, '_pfe_new_props') and (not hasattr(obj, '_pfe_overlay_owner'))

        def _by_gid(fig, gid):
            matches = fig.findobj(lambda item: item.get_gid() == gid and (_native(item) or hasattr(item, '_pfe_new_props')))
            matches.extend((c for ax in fig.axes for c in ax.containers if getattr(c, '_pyfigedit_gid', None) == gid))
            if len(matches) != 1:
                raise KeyError(f'Artist gid {gid!r} is missing or is not unique')
            return getattr(matches[0], '_colorbar', matches[0])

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

        def _require_data_value(ax, axis, value):
            value = float(value)
            if not np.isfinite(value):
                raise ValueError('Overlay data coordinates must be finite')
            if getattr(ax, 'get_' + axis + 'scale')() == 'log' and value <= 0:
                raise ValueError('Overlay data coordinates on a log axis must be positive')
            if getattr(ax, 'get_' + axis + 'scale')() == 'logit' and (not 0 < value < 1):
                raise ValueError('Overlay coordinates on a logit axis must lie between zero and one')
            return value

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
            if kind == 'note':
                target, transform = (fig, fig.transFigure)
                if 'panel' in p:
                    target = _panel(fig, p['panel'])
                    transform = target.transAxes
                draw_text = target.text2D if getattr(target, 'name', None) == '3d' else target.text
                obj = draw_text(x, 1 - y, str(p.get('text', 'Text')), transform=transform, ha=p.get('ha', 'left'), va=p.get('va', 'top'), **style)
                if 'panel' in p:
                    obj.set_in_layout(False)
                _edit_text(fig, obj, p)
            else:
                style.update({'linewidth': p.get('linewidth', 1.5), 'linestyle': p.get('linestyle', '-'), 'edgecolor': p.get('color', '#000000'), 'facecolor': p.get('facecolor', 'none')})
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

        def _prepare_colorbars(fig):
            """Repair Matplotlib callbacks and remove hooks after a Figure deepcopy."""
            bars = [ax._colorbar for ax in fig.axes if hasattr(ax, '_colorbar')]
            for cb in bars:
                for child in cb.ax._children:
                    child._remove_method = cb.ax._children.remove
                registry = cb.mappable.callbacks
                attached = False
                for cid, ref in list(registry.callbacks.get('changed', {}).items()):
                    callback = ref()
                    owner = getattr(callback, '__self__', None)
                    if isinstance(owner, Colorbar):
                        if owner not in bars:
                            registry.disconnect(cid)
                        elif owner is cb:
                            attached = True
                if not attached:
                    cb.mappable.colorbar_cid = registry.connect('changed', cb.update_normal)
                if getattr(cb.mappable, 'colorbar', None) not in bars:
                    cb.mappable.colorbar = cb

        def _refresh_colorbars(fig, mappables):
            for ax in fig.axes:
                if hasattr(ax, '_colorbar'):
                    cb = ax._colorbar
                    if cb.mappable in mappables:
                        cb.update_normal(cb.mappable)

        def _color_bounds(mode, center, low, high):
            import math
            if low is None or high is None or (not math.isfinite(low)) or (not math.isfinite(high)) or (low >= high):
                raise ValueError('Color range requires finite vmin < vmax')
            if mode == 'log' and low <= 0:
                raise ValueError('Log color ranges require strictly positive vmin and vmax')
            if mode == 'twoslope' and (not low < center < high):
                raise ValueError('TwoSlope color range must satisfy vmin < vcenter < vmax')
            return (float(low), float(high))

        def _color_mode(norm):
            from matplotlib.colors import LogNorm, Normalize, SymLogNorm, TwoSlopeNorm
            return {Normalize: 'linear', LogNorm: 'log', TwoSlopeNorm: 'twoslope', SymLogNorm: 'symlog'}.get(type(norm), 'custom')

        def _color_config(obj, spec):
            import math
            mode = spec.get('normMode', _color_mode(obj.norm))
            if mode not in ('linear', 'log', 'twoslope', 'symlog'):
                raise ValueError('Color normalization must be linear, log, twoslope, or symlog')
            if spec.get('cfit', 'data') not in ('data', 'symmetric'):
                raise ValueError('Color fit must be data or symmetric')
            for key in ('vmin', 'vmax', 'vcenter', 'linthresh'):
                if key in spec and (isinstance(spec[key], bool) or not isinstance(spec[key], (int, float)) or (not math.isfinite(spec[key]))):
                    raise ValueError(f'{key} must be a finite number')
            if 'vcenter' in spec and mode != 'twoslope':
                raise ValueError('vcenter applies only to a TwoSlope normalization')
            if 'linthresh' in spec and mode != 'symlog':
                raise ValueError('linthresh applies only to a symmetric-log normalization')
            center = float(spec.get('vcenter', getattr(obj.norm, 'vcenter', 0)))
            threshold = float(spec.get('linthresh', getattr(obj.norm, 'linthresh', 1)))
            if mode == 'symlog' and threshold <= 0:
                raise ValueError('Symmetric-log linthresh must be positive')
            return (mode, center, threshold)

        def _color_eligibility(obj):
            import numpy as np
            from matplotlib.image import AxesImage
            mode = _color_mode(obj.norm)
            if mode == 'custom':
                return (False, 'Boundary and custom normalizations retain their authored calibration; only the colormap can be changed')
            array = obj.get_array()
            if array is None:
                return (False, 'No scalar array is attached to this color scale')
            if isinstance(obj, AxesImage) and array.ndim == 3:
                return (False, 'RGB/RGBA images contain literal colors and have no editable scalar normalization')
            if not np.issubdtype(array.dtype, np.number) and (not np.issubdtype(array.dtype, np.bool_)):
                return (False, 'Color normalization requires a real numeric scalar array')
            if np.issubdtype(array.dtype, np.complexfloating):
                return (False, 'Complex-valued color arrays require an authored normalization')
            return (True, '')

        def _color_fitted_bounds(infos, mode, center, fit):
            import math
            usable = [info for info in infos if info['count']]
            if not usable:
                raise ValueError('Cannot fit a color range without finite unmasked scalar samples')
            if mode == 'log':
                if fit == 'symmetric':
                    raise ValueError('Zero-symmetric color ranges are incompatible with log normalization')
                positive = [info['positiveMin'] for info in usable if info['positiveMin'] is not None]
                if not positive:
                    raise ValueError('Log color fitting requires positive finite samples')
                low, high = (min(positive), max((info['max'] for info in usable)))
            else:
                low, high = (min((info['min'] for info in usable)), max((info['max'] for info in usable)))
            if fit == 'symmetric':
                radius = max(abs(low), abs(high))
                if mode == 'twoslope' and radius <= abs(center):
                    radius = max(radius, 2 * abs(center))
                radius = radius or 1.0
                low, high = (-radius, radius)
            elif mode == 'twoslope' and (not low < center < high):
                radius = max(abs(low - center), abs(high - center)) or max(abs(center) * 0.05, 1.0)
                low, high = (center - radius, center + radius)
            elif low == high:
                if mode == 'log':
                    low, high = (low / math.sqrt(10), high * math.sqrt(10))
                else:
                    pad = abs(low) * 0.05 or 0.05
                    low, high = (low - pad, high + pad)
            return _color_bounds(mode, center, low, high)

        def _color_info(obj):
            import numpy as np
            mode = _color_mode(obj.norm)
            eligible, reason = _color_eligibility(obj)
            info = {'norm': mode, 'min': None, 'max': None, 'positiveMin': None, 'nonpositive': 0, 'count': 0, 'eligible': eligible}
            if mode == 'twoslope':
                info['vcenter'] = float(obj.norm.vcenter)
            if mode == 'symlog':
                info['linthresh'] = float(obj.norm.linthresh)
                info['base'] = float(obj.norm._scale.base)
                info['linscale'] = float(obj.norm._scale.linscale)
            if not eligible:
                info['reason'] = reason
                return info
            array = np.ma.asarray(obj.get_array())
            data = np.ma.getdata(array)
            valid = np.isfinite(data)
            mask = np.ma.getmask(array)
            if np.ndim(mask):
                valid &= ~mask
            elif bool(mask):
                valid = np.zeros_like(valid, dtype=bool)
            values = data[valid]
            info['count'] = int(values.size)
            if values.size:
                low, high = (values.min(), values.max())
                positive = values > 0
                info.update(min=float(low), max=float(high), nonpositive=int(values.size - np.count_nonzero(positive)))
                if np.any(positive):
                    info['positiveMin'] = float(values.min(where=positive, initial=high))
            else:
                info['reason'] = 'The scalar array has no finite unmasked samples'
            return info

        def _color_members(fig):
            from matplotlib.cm import ScalarMappable
            result, seen = ([], set())
            for obj in fig.findobj():
                if isinstance(obj, ScalarMappable) and (not hasattr(getattr(obj, 'axes', None), '_colorbar')):
                    if id(obj) not in seen:
                        result.append(obj)
                        seen.add(id(obj))
            for ax in fig.axes:
                if hasattr(ax, '_colorbar'):
                    obj = ax._colorbar.mappable
                    if id(obj) not in seen:
                        result.append(obj)
                        seen.add(id(obj))
            return result

        def _guard_tick_density(axis, low, high):
            """Bound fixed-step allocations before a Locator can construct its array."""
            from matplotlib.ticker import MultipleLocator
            for loc in (axis.get_major_locator(), axis.get_minor_locator()):
                if isinstance(loc, MultipleLocator):
                    step = getattr(getattr(loc, '_edge', None), 'step', None)
                    if step and abs(float(high) - float(low)) / step > 998:
                        raise ValueError('Over 1,000 ticks. Narrow the limits or increase spacing.')

        def _colorbar_symlog_states(fig, plans):
            import numpy as np
            from matplotlib.ticker import AutoLocator, LogFormatterMathtext, LogFormatterSciNotation, LogLocator, ScalarFormatter, SymmetricalLogLocator
            states = []
            for ax in fig.axes:
                if not hasattr(ax, '_colorbar'):
                    continue
                cb = ax._colorbar
                for unit, replacement, reuse, low, high in plans:
                    if cb.mappable not in unit['members']:
                        continue
                    if reuse or _color_mode(replacement) == 'symlog':
                        _guard_tick_density(ax.yaxis if cb.orientation == 'vertical' else ax.xaxis, low, high)
                    if reuse or _color_mode(replacement) != 'symlog':
                        continue
                    locator, formatter = (cb.locator, cb.formatter)
                    old_mode = _color_mode(unit['norm'])
                    expected = {'linear': AutoLocator, 'twoslope': AutoLocator, 'log': LogLocator, 'symlog': SymmetricalLogLocator}.get(old_mode)
                    custom = type(locator) is not expected
                    if type(locator) is AutoLocator and getattr(locator, '_nbins', 'auto') != 'auto':
                        custom = True
                    if old_mode == 'symlog' and type(locator) is SymmetricalLogLocator and (locator is not getattr(cb, '_pfe_color_auto_locator', None)):
                        custom |= not np.isclose(locator._linthresh, unit['norm'].linthresh) or not np.isclose(locator._base, unit['norm']._scale.base) or locator.numticks != 15
                    if type(locator) is LogLocator and old_mode == 'log':
                        custom |= not np.isclose(locator._base, unit['norm']._scale.base)
                    custom_formatter = type(formatter) not in (ScalarFormatter, LogFormatterSciNotation, LogFormatterMathtext)
                    states.append((cb, locator if custom else None, formatter if custom_formatter else None, replacement))
            return states

        def _finish_symlog_ticks(states):
            import math
            from matplotlib.ticker import SymmetricalLogLocator
            for cb, authored, formatter, norm in states:
                if authored is None:
                    base = norm._scale.base
                    threshold = base ** math.ceil(math.log(norm.linthresh, base) - 1e-12)
                    locator = SymmetricalLogLocator(base=base, linthresh=threshold)
                    locator.set_params(numticks=9)
                    cb._pfe_color_auto_locator = locator
                else:
                    locator = authored
                cb.locator = locator
                if formatter is not None:
                    cb.formatter = formatter

        def _make_color_norm(original, mode, center, threshold, low, high):
            from matplotlib.colors import LogNorm, Normalize, SymLogNorm, TwoSlopeNorm
            clip = original.clip
            if mode == 'linear':
                return Normalize(low, high, clip=clip)
            if mode == 'log':
                return LogNorm(low, high, clip=clip)
            if mode == 'twoslope':
                norm = TwoSlopeNorm(center, low, high)
                norm.clip = clip
                return norm
            native = _color_mode(original) == 'symlog'
            return SymLogNorm(threshold, linscale=original._scale.linscale if native else 1, base=original._scale.base if native else 10, vmin=low, vmax=high, clip=clip)

        def _merge_color_spec(original, patch):
            merged = dict(original)
            if 'cfit' in patch:
                for key in ('vmin', 'vmax'):
                    if key not in patch:
                        merged.pop(key, None)
            elif any((key in patch for key in ('vmin', 'vmax'))):
                merged.pop('cfit', None)
                if 'cgroup' not in patch:
                    merged.pop('cgroup', None)
            merged.update(patch)
            mode = merged.get('normMode')
            if mode is not None:
                if mode != 'twoslope' and 'vcenter' not in patch:
                    merged.pop('vcenter', None)
                if mode != 'symlog' and 'linthresh' not in patch:
                    merged.pop('linthresh', None)
            return merged

        def _repair_color_callbacks(members):
            """Rebind built-in weak callbacks retained by Matplotlib deepcopy."""
            from matplotlib.cm import ScalarMappable
            from matplotlib.colorizer import Colorizer
            colorizers = {obj._colorizer for obj in members if hasattr(obj, '_colorizer')}
            for obj in members:
                colorizer = getattr(obj, '_colorizer', None)
                if colorizer is None:
                    continue
                registry = colorizer.callbacks
                for cid, ref in list(registry.callbacks.get('changed', {}).items()):
                    owner = getattr(ref(), '__self__', None)
                    if isinstance(owner, ScalarMappable) and owner not in members:
                        registry.disconnect(cid)
                obj._id_colorizer = registry.connect('changed', obj.changed)
            for colorizer in colorizers:
                registry = colorizer.norm.callbacks
                for cid, ref in list(registry.callbacks.get('changed', {}).items()):
                    owner = getattr(ref(), '__self__', None)
                    if isinstance(owner, Colorizer) and owner not in colorizers:
                        registry.disconnect(cid)
                colorizer._id_norm = registry.connect('changed', colorizer.changed)

        def _set_color_scales(fig, entries):
            """Validate every requested range before mutating any native normalization."""
            members = _color_members(fig)
            for obj, _ in entries:
                if obj not in members:
                    members.append(obj)
            units = {}
            for obj in members:
                unit = units.setdefault(id(obj.norm), {'norm': obj.norm, 'members': [], 'patch': {}, 'original': {}})
                unit['members'].append(obj)
                if not unit['original']:
                    unit['original'] = dict(getattr(obj, '_pfe_color_spec', {}))
            touched = set()
            for obj, patch in entries:
                eligible, reason = _color_eligibility(obj)
                if not eligible:
                    raise ValueError(reason)
                unit = units[id(obj.norm)]
                for key, value in patch.items():
                    if key in unit['patch'] and unit['patch'][key] != value:
                        raise ValueError(f'Linked/shared color scales have conflicting {key} requests')
                    unit['patch'][key] = value
                touched.add(id(obj.norm))
            for unit in units.values():
                unit['spec'] = _merge_color_spec(unit['original'], unit['patch'])
            groups = {units[key]['spec'].get('cgroup') for key in touched}
            groups.discard(None)
            groups.discard('')
            for key, unit in units.items():
                if unit['spec'].get('cgroup') in groups:
                    touched.add(key)
            batches = {}
            for key in sorted(touched):
                unit = units[key]
                group = unit['spec'].get('cgroup')
                batches.setdefault(('group', group) if group else ('norm', key), []).append(unit)
            cache, plans = ({}, [])
            for batch in batches.values():
                fits = {unit['spec']['cfit'] for unit in batch if 'cfit' in unit['spec']}
                if len(fits) > 1:
                    raise ValueError('Grouped color scales must use the same data/symmetric fit')
                fit = next(iter(fits), None)
                pool = [obj for unit in batch for obj in unit['members'] if _color_eligibility(obj)[0]]
                common_bounds = None
                if fit:
                    for obj in pool:
                        if id(obj) not in cache:
                            cache[id(obj)] = _color_info(obj)
                    if len(batch) > 1:
                        if any(('vmin' in item['spec'] or 'vmax' in item['spec'] for item in batch)):
                            raise ValueError('Grouped fitted ranges cannot also specify manual endpoints')
                        configs = [_color_config(next((item for item in unit['members'] if _color_eligibility(item)[0])), unit['spec']) for unit in batch]
                        pooled_mode = 'log' if all((config[0] == 'log' for config in configs)) else 'linear'
                        low, high = _color_fitted_bounds([cache[id(item)] for item in pool], pooled_mode, 0, fit)
                        for mode, center, _ in configs:
                            if mode == 'twoslope' and (not low < center < high):
                                if fit == 'symmetric':
                                    radius = max(abs(low), abs(high), 2 * abs(center)) or 1
                                    low, high = (-radius, radius)
                                else:
                                    radius = max(abs(low - center), abs(high - center)) or 1
                                    low, high = (center - radius, center + radius)
                        common_bounds = (low, high)
                for unit in batch:
                    obj = next((item for item in unit['members'] if _color_eligibility(item)[0]))
                    spec, original = (unit['spec'], unit['norm'])
                    mode, center, threshold = _color_config(obj, spec)
                    if spec.get('normMode') == 'log':
                        for item in unit['members']:
                            if _color_eligibility(item)[0]:
                                if id(item) not in cache:
                                    cache[id(item)] = _color_info(item)
                                if cache[id(item)]['nonpositive']:
                                    raise ValueError('Explicit log normalization requires strictly positive unmasked data; mask or remove nonpositive samples first')
                    low, high = (original.vmin, original.vmax)
                    if fit:
                        low, high = common_bounds if common_bounds is not None else _color_fitted_bounds([cache[id(item)] for item in pool], mode, center, fit)
                    if low is None or high is None:
                        if id(obj) not in cache:
                            cache[id(obj)] = _color_info(obj)
                        low, high = _color_fitted_bounds([cache[id(obj)]], mode, center, 'data')
                    low, high = (spec.get('vmin', low), spec.get('vmax', high))
                    low, high = _color_bounds(mode, center, low, high)
                    replacement = _make_color_norm(original, mode, center, threshold, low, high)
                    reuse = _color_mode(original) == mode and (mode != 'twoslope' or original.vcenter == center) and (mode != 'symlog' or original.linthresh == threshold)
                    plans.append((unit, replacement, reuse, low, high))
            changed = []
            symlog_ticks = _colorbar_symlog_states(fig, plans)
            _repair_color_callbacks(members)
            for unit, replacement, reuse, low, high in plans:
                if reuse:
                    original = unit['norm']
                    with original.callbacks.blocked():
                        original.vmin, original.vmax = (low, high)
                    original.callbacks.process('changed')
                else:
                    for obj in unit['members']:
                        obj.set_norm(replacement)
                for obj in unit['members']:
                    obj._pfe_color_spec = dict(unit['spec'])
                    changed.append(obj)
            _finish_symlog_ticks(symlog_ticks)
            return changed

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
            if _units(_by_gid(fig, 'panel_1')) != ('ps', 'eV'):
                raise KeyError('gid:panel_1')
            if _kind(_by_gid(fig, 'panel_1')) != 'axes':
                raise KeyError('gid:panel_1')
            if _units(_by_gid(fig, 'panel_2')) != ('ps', ''):
                raise KeyError('gid:panel_2')
            if _kind(_by_gid(fig, 'panel_2')) != 'axes':
                raise KeyError('gid:panel_2')
            if _by_gid(fig, 'response_2').axes is not _by_gid(fig, 'panel_2'):
                raise KeyError('gid:response_2')
            if _kind(_by_gid(fig, 'response_2')) != 'image':
                raise KeyError('gid:response_2')
        except (IndexError, KeyError, TypeError, AttributeError, ValueError) as changed:
            warnings.warn(f'Figure targets changed. Layout skipped ({changed}). Check panel labels or use unique gids.', stacklevel=2)
            return fig
        legend_sources = _legend_sources(fig)
        legend_changes = []
        overridden_legend_labels = []
        _prepare_colorbars(fig)
        changed_mappables = []
        color_entries = []
        artist = _by_gid(fig, 'response_2')
        color_entries.append((getattr(artist, 'mappable', artist), {'cfit': 'symmetric'}))
        changed_mappables.extend(_set_color_scales(fig, color_entries))
        legend_changes.extend(((artist, {
            'vmin': artist.norm.vmin, 'vmax': artist.norm.vmax,
        }) for artist in changed_mappables))
        _refresh_colorbars(fig, changed_mappables)
        _sync_legends(legend_sources, legend_changes, overridden_legend_labels)
        _new_overlays(fig, {
            'new:label-a': {
                'kind': 'note', 'panel': 'gid:panel_1', 'text': '(a)', 'x': 0, 'y': 0,
                'dx': -0.073, 'dy': -0.055, 'size': 10, 'weight': 'bold', 'color': '#151A24',
                'family': 'DejaVu Sans', 'style': 'normal', 'ha': 'left', 'va': 'center',
                'alpha': 1, 'rotation': 0, 'zorder': 15, 'visible': True,
            },
            'new:time-a': {
                'kind': 'vline', 'panel': 'gid:panel_1', 'value': 0, 'color': '#465366',
                'alpha': 0.7, 'linewidth': 0.65, 'linestyle': '--', 'zorder': 3,
                'visible': True,
            },
            'new:label-b': {
                'kind': 'note', 'panel': 'gid:panel_2', 'text': '(b)', 'x': 0, 'y': 0,
                'dx': -0.047, 'dy': -0.055, 'size': 10, 'weight': 'bold', 'color': '#151A24',
                'family': 'DejaVu Sans', 'style': 'normal', 'ha': 'left', 'va': 'center',
                'alpha': 1, 'rotation': 0, 'zorder': 15, 'visible': True,
            },
            'new:time-b': {
                'kind': 'vline', 'panel': 'gid:panel_2', 'value': 0, 'color': '#465366',
                'alpha': 0.7, 'linewidth': 0.65, 'linestyle': '--', 'zorder': 3,
                'visible': True,
            },
        }, False)
        return fig
    return apply_pyfigedit(fig)


if __name__ == "__main__":
    fig = make_figure()
    # fig.savefig("figure.pdf")
