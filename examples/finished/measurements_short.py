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
        from pyfigedit import apply_layout
        settings = {
            'edits': {
                'fig': {'width': 88.0, 'height': 53.37704918032788},
                'gid:response': {
                    'spinecolor': '#222222', 'spinewidth': 0.5, 'gridY': False,
                    'gridcolor': '#c6cbd2', 'gridalpha': 0.5, 'gridwidth': 0.35, 'ymin': -0.08,
                    'ymax': 1.22,
                },
                'gid:response/title': {'size': 8.0, 'family': 'Arial'},
                'gid:response/xlabel': {'size': 7.0, 'family': 'Arial'},
                'gid:response/ylabel': {'size': 7.0, 'family': 'Arial'},
                'gid:response/xticks': {
                    'size': 6.5, 'color': '#222222', 'family': 'Arial', 'pad': 2.0,
                    'length': 2.5, 'width': 0.5,
                },
                'gid:response/yticks': {
                    'size': 6.5, 'color': '#222222', 'family': 'Arial', 'pad': 2.0,
                    'length': 2.5, 'width': 0.5,
                },
                'gid:trace_a': {
                    'linewidth': 1.0, 'color': '#0072b2', 'markerfacecolor': '#0072b2',
                    'markeredgecolor': '#0072b2',
                },
                'gid:trace_b': {
                    'linewidth': 1.0, 'color': '#d55e00', 'markerfacecolor': '#d55e00',
                    'markeredgecolor': '#d55e00', 'linestyle': '--',
                },
                'gid:band_a': {
                    'linewidth': 0.5, 'facecolor': '#0072b2', 'edgecolor': '#0072b2',
                },
                'gid:band_b': {
                    'linewidth': 0.5, 'facecolor': '#d55e00', 'edgecolor': '#d55e00',
                },
                'gid:onset': {'size': 7.0, 'family': 'Arial', 'dx': -0.12, 'dy': -0.11},
                'gid:response/legend0': {
                    'size': 6.5, 'titlesize': 6.5, 'family': 'Arial', 'titlefamily': 'Arial',
                    'dx': -0.025, 'dy': -0.025,
                },
                'new:panel-a': {
                    'kind': 'note', 'text': '(a)', 'x': 0.02, 'y': 0.035, 'size': 8,
                    'family': 'Arial', 'panel': 'gid:response', 'weight': 'bold',
                    'color': '#222222',
                },
            },
            'anchors': {
                'fig': ['figure', 'Figure'], 'gid:response': ['axes', 'Axes 1', '', 's', 'V'],
                'gid:response/title': ['title', 'Title'],
                'gid:response/xlabel': ['xlabel', 'X label'],
                'gid:response/ylabel': ['ylabel', 'Y label'],
                'gid:response/xticks': ['ticks', 'X ticks'],
                'gid:response/yticks': ['ticks', 'Y ticks'],
                'gid:trace_a': ['line', 'Sensor A', '', 'parent', 'gid:response'],
                'gid:trace_b': ['line', 'Sensor B', '', 'parent', 'gid:response'],
                'gid:band_a': ['patch', 'Fill 1', '', 'parent', 'gid:response'],
                'gid:band_b': ['patch', 'Fill 2', '', 'parent', 'gid:response'],
                'gid:onset': ['annotation', 'Input on'],
                'gid:response/legend0': ['legend', 'Legend'],
            },
        }
        return apply_layout(fig, settings)
    return apply_pyfigedit(fig)
