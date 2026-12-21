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
        from pyfigedit import apply_layout
        settings = {
            'edits': {
                'gid:response_2': {'cfit': 'symmetric'},
                'new:label-a': {
                    'kind': 'note', 'panel': 'gid:panel_1', 'text': '(a)', 'x': 0, 'y': 0,
                    'dx': -0.073, 'dy': -0.055, 'size': 10, 'weight': 'bold',
                    'color': '#151A24', 'family': 'DejaVu Sans', 'style': 'normal',
                    'ha': 'left', 'va': 'center', 'alpha': 1, 'rotation': 0, 'zorder': 15,
                    'visible': True,
                },
                'new:time-a': {
                    'kind': 'vline', 'panel': 'gid:panel_1', 'value': 0, 'color': '#465366',
                    'alpha': 0.7, 'linewidth': 0.65, 'linestyle': '--', 'zorder': 3,
                    'visible': True,
                },
                'new:label-b': {
                    'kind': 'note', 'panel': 'gid:panel_2', 'text': '(b)', 'x': 0, 'y': 0,
                    'dx': -0.047, 'dy': -0.055, 'size': 10, 'weight': 'bold',
                    'color': '#151A24', 'family': 'DejaVu Sans', 'style': 'normal',
                    'ha': 'left', 'va': 'center', 'alpha': 1, 'rotation': 0, 'zorder': 15,
                    'visible': True,
                },
                'new:time-b': {
                    'kind': 'vline', 'panel': 'gid:panel_2', 'value': 0, 'color': '#465366',
                    'alpha': 0.7, 'linewidth': 0.65, 'linestyle': '--', 'zorder': 3,
                    'visible': True,
                },
            },
            'anchors': {
                'gid:panel_1': ['axes', 'Condition A', '', 'ps', 'eV'],
                'gid:panel_2': ['axes', 'Condition B', '', 'ps', ''],
                'gid:response_2': ['image', 'Image 1', 'Condition B', 'parent', 'gid:panel_2'],
            },
        }
        return apply_layout(fig, settings)
    return apply_pyfigedit(fig)
