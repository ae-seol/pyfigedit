def make_figure(database="results.sqlite"):
    """Plot saved results. Choose another database with the same panel and series keys."""
    import sqlite3
    from contextlib import closing
    from io import BytesIO
    from pathlib import Path

    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib import colors
    from matplotlib.collections import LineCollection, PolyCollection
    from matplotlib.patches import Rectangle

    def load_panel(db, panel, expected):
        metadata = db.execute(
            "SELECT series, gid, kind, x_unit, y_unit FROM series_info WHERE panel=?",
            (panel,),
        ).fetchall()
        identity = {key: (gid, kind, x_unit, y_unit) for key, gid, kind, x_unit, y_unit in metadata}
        for key, contract in expected.items():
            if identity.get(key) != contract:
                raise ValueError(f"Missing series, different type or units in {panel} / {key}")
        rows = db.execute(
            "SELECT series, field, data, mask, dtype, shape FROM results WHERE panel = ? ORDER BY series, field",
            (panel,),
        )
        series = {}
        import json
        for key, field, blob, mask, dtype, shape in rows:
            if key not in expected:
                continue
            value = np.load(BytesIO(blob), allow_pickle=False)
            if str(value.dtype) != dtype or list(value.shape) != json.loads(shape):
                raise ValueError(f"Invalid column metadata in {panel} / {key} / {field}")
            if mask is not None:
                mask = np.load(BytesIO(mask), allow_pickle=False)
                if mask.shape != value.shape or mask.dtype != bool:
                    raise ValueError(f"Invalid mask in {panel} / {key} / {field}")
                value = np.ma.array(value, mask=mask)
            series.setdefault(key, {})[field] = value
        return series

    uri = Path(database).expanduser().resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
        data_1 = load_panel(db, 'response',
            {'response.mean': ('response.mean', 'Line2D', 's', 'mV'),
             'response.reference': ('response.reference', 'Line2D', 's', 'mV'),
             'response.se': ('response.se', 'FillBetweenPolyCollection', 's', 'mV')})
        data_2 = load_panel(db, 'residual',
            {'residual.difference': ('residual.difference', 'PathCollection', 's', 'mV')})

    fig = plt.figure(figsize=[5.8, 4.2], dpi=100.0, facecolor=(1.0, 1.0, 1.0, 1.0), layout='none')

    # Panel 1
    ax_1 = ax = fig.add_axes((0.16, 0.5159907834101383, 0.7999999999999999, 0.39400921658986177), gid='response', facecolor=(1.0, 1.0, 1.0, 1.0))
    ax._pyfigedit_units = ('s', 'mV')
    data = data_1
    s = data['response.mean']
    series_1_1, = ax.plot(s['x'], s['y'], gid='response.mean', label='Mean', zorder=2, visible=True, rasterized=False, color='#2358AB', linewidth=1.45, linestyle='-', marker='None', markersize=6.0, markeredgecolor='#2358AB', markerfacecolor='#2358AB', markeredgewidth=1.0, drawstyle='default')
    s = data['response.se']
    series_1_2 = ax.fill_between(s['x'], s['y1'], s['y2'], gid='response.se', label='$\\pm 1$ SE', zorder=1, alpha=0.22, visible=True, rasterized=False, facecolor=[0.13725490196078433, 0.34509803921568627, 0.6705882352941176, 0.22], edgecolor=[0.13725490196078433, 0.34509803921568627, 0.6705882352941176, 0.22], linewidth=0)
    s = data['response.reference']
    series_1_3, = ax.plot(s['x'], s['y'], gid='response.reference', label='Reference', zorder=2, visible=True, rasterized=False, color='#B84B27', linewidth=1.5, linestyle='--', marker='None', markersize=6.0, markeredgecolor='#B84B27', markerfacecolor='#B84B27', markeredgewidth=1.0, drawstyle='default')
    ax.set_xlim((0.0, 12.0))
    ax.set_xlabel('', labelpad=4.0, fontsize=10.0, family=['sans-serif'], weight='normal', style='normal', color='black', rotation=0.0, math_fontfamily='dejavusans')
    ax.tick_params(axis='x', labelsize=8.0, labelcolor='black', width=0.8, length=3.5, direction='out', labelrotation=0.0, pad=3.5, labelbottom=False, labeltop=False)
    ax.set_ylim((0.05692639105915183, 1.4989672915228407))
    ax.set_ylabel('Signal (mV)', labelpad=4.0, fontsize=10.0, family=['sans-serif'], weight='normal', style='normal', color='black', rotation=90.0, math_fontfamily='dejavusans')
    ax.tick_params(axis='y', labelsize=8.0, labelcolor='black', width=0.8, length=3.5, direction='out', labelrotation=0.0, pad=3.5, labelleft=True, labelright=False)
    ax.set_title('(a)  Recorded signal', loc='left', fontsize=10.0, family=['sans-serif'], weight='bold', style='normal', color='black', rotation=0.0, math_fontfamily='dejavusans')
    ax.spines['left'].set(visible=True, color=(0.0, 0.0, 0.0, 1.0), linewidth=0.8)
    ax.spines['right'].set(visible=False, color=(0.0, 0.0, 0.0, 1.0), linewidth=0.8)
    ax.spines['bottom'].set(visible=True, color=(0.0, 0.0, 0.0, 1.0), linewidth=0.8)
    ax.spines['top'].set(visible=False, color=(0.0, 0.0, 0.0, 1.0), linewidth=0.8)

    # Panel 2
    ax_2 = ax = fig.add_axes((0.16, 0.15000000000000002, 0.7999999999999999, 0.21889400921658986), gid='residual', facecolor=(1.0, 1.0, 1.0, 1.0), sharex=ax_1)
    ax._pyfigedit_units = ('s', 'mV')
    data = data_2
    s = data['residual.difference']
    from matplotlib.path import Path as MarkerPath
    marker = MarkerPath(s['marker'], s.get('codes'))
    series_2_1 = ax.scatter(s['x'], s['y'], s=s['sizes'], marker=marker, c=s['colors'], edgecolors=s['edges'], linewidths=s['widths'], gid='residual.difference', zorder=1, visible=True, rasterized=False)
    ax.set_xlim((0.0, 12.0))
    ax.set_xlabel('Time (s)', labelpad=4.0, fontsize=10.0, family=['sans-serif'], weight='normal', style='normal', color='black', rotation=0.0, math_fontfamily='dejavusans')
    ax.tick_params(axis='x', labelsize=8.0, labelcolor='black', width=0.8, length=3.5, direction='out', labelrotation=0.0, pad=3.5, labelbottom=True, labeltop=False)
    ax.set_ylim((-0.048248999090734594, 0.24149531165345556))
    ax.set_ylabel('$\\Delta V$ (mV)', labelpad=4.0, fontsize=10.0, family=['sans-serif'], weight='normal', style='normal', color='black', rotation=90.0, math_fontfamily='dejavusans')
    ax.tick_params(axis='y', labelsize=8.0, labelcolor='black', width=0.8, length=3.5, direction='out', labelrotation=0.0, pad=3.5, labelleft=True, labelright=False)
    ax.set_title('(b)  Difference from reference', loc='left', fontsize=10.0, family=['sans-serif'], weight='bold', style='normal', color='black', rotation=0.0, math_fontfamily='dejavusans')
    ax.spines['left'].set(visible=True, color=(0.0, 0.0, 0.0, 1.0), linewidth=0.8)
    ax.spines['right'].set(visible=False, color=(0.0, 0.0, 0.0, 1.0), linewidth=0.8)
    ax.spines['bottom'].set(visible=True, color=(0.0, 0.0, 0.0, 1.0), linewidth=0.8)
    ax.spines['top'].set(visible=False, color=(0.0, 0.0, 0.0, 1.0), linewidth=0.8)
    legend = ax_1.legend([series_1_1, series_1_2, series_1_3], ['Mean', '$\\pm 1$ SE', 'Reference'], bbox_transform=fig.transFigure, loc='lower left', bbox_to_anchor=(0.7827490421455938, 0.7658015046296297), borderaxespad=0, frameon=False, ncols=1, title='', fontsize=8.0)
    legend.get_texts()[0].set(fontsize=8.0, family=['sans-serif'], weight='normal', style='normal', color='black', rotation=0.0, math_fontfamily='dejavusans')
    legend.get_texts()[1].set(fontsize=8.0, family=['sans-serif'], weight='normal', style='normal', color='black', rotation=0.0, math_fontfamily='dejavusans')
    legend.get_texts()[2].set(fontsize=8.0, family=['sans-serif'], weight='normal', style='normal', color='black', rotation=0.0, math_fontfamily='dejavusans')
    return fig
