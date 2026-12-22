# Convert analysis code into an editable figure

## Choose the boundary

Find the last operation producing scientific values. Filtering, calibration, resampling, aggregation, fitting, confidence intervals, background subtraction, binning and normalization all belong **before** this boundary. Retain only the values entering the drawing calls. Preserve units, missing points, ordering, errors, bin edges, image extents and color normalization. Do not save credentials, raw input tables, a database connection, a model, an executable pickle or a notebook namespace in the results file.

Give each panel a stable name such as `spectra` or `residuals` and each series a stable identifier such as `fit_A`. Use `ax.set_gid("spectra")` and `ax.plot(..., gid="fit_A")`. Use globally unique IDs for native artists. Keep identical physical scales linked when originally shared.

For a Python-only workflow pass a nested mapping to `pyfigedit.edit(make_figure, data)`. Each series should have `x`, `y`, `x_unit` and `y_unit`. Assign panel gids and dotted series gids such as `panel_a.experiment`. Before returning the figure, call `pyfigedit.bind_data(fig, data)` to verify the links when PyFigEdit is available. Do not infer physical units from column names. A missing unit is an empty string. On a changed unit, verify and reset the affected limits before reuse.

## Existing Python

For an ordinary script or function that returns a Figure, Axes or tuple, run the converter against a trusted copy. Explicitly set the entry point when there are several builders. Each `--data` stages a file. NPZ keys and file stems bind to matching argument names. Named JSON arguments can refer to staged variables using `"$variable"`. A custom loader can take a file path through `"$sample_path"`. A script with project imports may need its original working directory or analysis environment. The converter selects one figure. Split multiple output figures into separate calls.

```python
from pyfigedit import freeze, edit

# Use this in the original notebook. The analysis has already finished.
source, db = freeze(fig, out="paper-edit")
session = edit(source, files=[db], block=False)
```

Alternatively use `freeze(plot_fn, x, y, out="paper-edit")` with an inspectable function, or `freeze(session, out="revision")` on a live editor with committed edits. Use only one route. A Python script can run arbitrary code, even with save and show suppressed. Inspect database writes, training calls and network operations before running. Prefer a trusted existing result when rerunning would be unsafe.

## Data contract

The SQLite file contains `panels(panel, title, xlabel, ylabel)` and `results(panel, series, field, dtype, shape, data, mask)`. The primary key is the panel, series and field. The series_info table maps panel and series IDs to artist gids, kind, label, x_unit and y_unit. Each blob is a NumPy .npy stream loaded with `allow_pickle=False`. Masked arrays have a second blob. The generated `make_figure(database="results.sqlite")` opens a read-only connection, loads panels by name, uses native Matplotlib calls and returns the Figure before any display or save. Always keep user inputs in the database. Titles, units, style, physical dimensions, fixed display limits and keys belong in the renderer.

## Manual adapter

For layered renderers, inspect the caller and its immediate data inputs before capture. If the drawing function only reads an SVG, camera-projected polygons or a bitmap, flag this before presenting a result as editable 3D. A deeper pass follows the source into the pre-projection arrays. Do not trigger training or analysis to recreate missing inputs.

Use `pyfigedit.from_spatial_data(paths={"track": xyz}, fields={"field": (points, vectors)}, cameras=cameras)` for time × particle × XYZ paths and N × 3 field arrays. A field can also be a list of records with `p` and `f`. Supply camera angles in degrees, with a projection of `ortho` or `persp`. Use `pyfigedit.vector_field` in a manual renderer to keep both origins and vector components in the portable database. For static Plotly scatter3d, cone, surface or indexed mesh3d data, use `pyfigedit.from_plotly_3d` and verify styling and framing. Freeze with `require_3d=["track", "field"]` when those panels must be rotatable.

When an artist or renderer is unsupported, extract the final arrays at the boundary from a separate adapter. In Plotly, map traces to subplots by xaxis and yaxis and export the final trace values. For a non-Python pipeline use its own trusted export of the final result tables. Rebuild only drawing calls in Matplotlib. A raster image alone is insufficient for exact reconstruction. Explain any visual-only parts.

```python
from pyfigedit.transport import save_results

save_results("results.sqlite", {
    "signal": {"measured": {"x": time, "y": mean, "se": stderr}},
    "residuals": {"difference": {"x": time, "y": residuals}},
})
```

For this manual case write a single top-level function. Adapt the following template, including a mask when supplied.

```python
def make_figure(database="results.sqlite"):
    from contextlib import closing
    from io import BytesIO
    from pathlib import Path
    import sqlite3
    import numpy as np
    import matplotlib.pyplot as plt

    def read(panel, series):
        data = {}
        rows = db.execute(
            "SELECT field, data, mask FROM results WHERE panel=? AND series=?",
            (panel, series),
        )
        for field, blob, mask in rows:
            value = np.load(BytesIO(blob), allow_pickle=False)
            if mask is not None:
                value = np.ma.array(value, mask=np.load(BytesIO(mask), allow_pickle=False))
            data[field] = value
        if not data:
            raise ValueError((panel, series))
        return data

    with closing(sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        a = read("signal", "measured")
        b = read("residuals", "difference")
    fig, (ax, res) = plt.subplots(2, 1, sharex=True, layout="constrained")
    ax.set_gid("signal")
    res.set_gid("residuals")
    ax.errorbar(a["x"], a["y"], yerr=a["se"], label=r"$\mu \pm SE$")
    res.plot(b["x"], b["y"], gid="difference")
    ax.legend()
    return fig
```

If the results are already in a clean SQLite schema, prefer a drawing function with named, parameterized read-only queries over converting them again. See the installed `pyfigedit/demos/panels.py`. Split restricted tables away from the shareable database.

## Verify

Run the output in a fresh folder containing only the pair. Confirm there is exactly one top-level def and no raw-data access, network client, fitting or simulation. Compare every series with the original output, including masks, transformed or log axes, labels, legend order, bounds, inset relationships and color scales. Verify both visible appearance and numerical fidelity. Use a second compatible DB when available. If either comparison fails, repair the adapter or identify the remaining difference. Do not silently rerun expensive analysis to obtain a reference.
