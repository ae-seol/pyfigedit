def make_figure(database='results.sqlite', gain=1.0):
    """Change gain and rerun to see how an automatic y range follows the data."""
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

    def apply_pyfigedit(fig):
        from pyfigedit import apply_layout
        settings = {
            'edits': {
                'gid:spectra': {'xmin': 1.4, 'xmax': 1.72, 'yfit': 'window', 'ymargin': 0.072},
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
            },
            'anchors': {
                'gid:spectra': ['axes', 'Spectra', '', 'eV', 'a.u.'],
                'gid:map': ['axes', 'Spatial map', '', 'µm', 'µm'],
            },
        }
        return apply_layout(fig, settings)
    return apply_pyfigedit(fig)
