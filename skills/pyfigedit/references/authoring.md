# Convert analysis code into an editable figure

## Choose the boundary

Find the last operation producing scientific values. Filtering, calibration, resampling, aggregation, fitting, confidence intervals, background subtraction, binning and normalization all belong **before** this boundary. Retain only the values entering the drawing calls. Preserve units, missing points, ordering, errors, bin edges, image extents and color normalization. Do not save credentials, raw input tables, a database connection, a model, an executable pickle or a notebook namespace in the results file.

Give each panel a stable name such as `spectra` or `residuals` and each series a stable identifier such as `fit_A`. Use `ax.set_gid("spectra")` and `ax.plot(..., gid="fit_A")`. Use globally unique IDs for native artists. Keep identical physical scales linked when originally shared.

For a Python-only workflow pass a nested mapping to `pyfigedit.edit(make_figure, data)`. Each series should have `x`, `y`, `x_unit` and `y_unit`. Assign panel gids and dotted series gids such as `panel_a.experiment`. Before returning the figure, call `pyfigedit.bind_data(fig, data)` to verify the links when PyFigEdit is available. Do not infer physical units from column names. A missing unit is an empty string. On a changed unit, verify and reset the affected limits before reuse.

## Existing Python

For an ordinary script or function that returns a Figure, Axes or tuple, run the converter against a trusted copy. If a notebook kernel or process already holds the desired Figure, capture it there to avoid rerunning any analysis.

```python
from pyfigedit import freeze, edit

# Use this in the original notebook. The analysis has already finished.
source, db = freeze(fig, out="paper-edit")
session = edit(source, files=[db], block=False)
```

Alternatively use `freeze(plot_fn, x, y, out="paper-edit")` with an inspectable function, or `freeze(session, out="revision")` on a live editor with committed edits. Use only one route. A Python script can run arbitrary code, even with save and show suppressed. Inspect database writes, training calls and network operations before running. Prefer a trusted existing result when rerunning would be unsafe.

## Targeted conversion

Use only the options that resolve the current request. The tool accepts absolute paths. The equivalent CLI commands below use the skill directory as a starting point.

| Situation | Pass to `convert_figure` | CLI equivalent |
|---|---|---|
| A named plotting function | `entry="plot_summary"` | `--entry plot_summary` |
| A file and a named parameter | `files=[path]`, `arguments={"scale": 3}` | `--data summary.npz --arguments '{"scale":3}'` |
| Relative loaders or duplicate basenames | `cwd=working_directory` | `--cwd /path/to/project` |
| Reviewed notebook cells | `cells=[3,6]` | `--cells 3 6` |
| Second populated Figure | `figure_index=2` | `--figure-index 2` |

Each `--data` stages a file by basename. NPZ keys and file stems bind to matching arguments. Use `"$variable"` in JSON for a staged variable or `"$sample_path"` for a file path. Keep sibling imports beside the original script. When the author loads `runA/data.csv` and `runB/data.csv`, preserve both directories under the selected working directory. Omit those two files from the flat staging list.

For an unknown notebook, inspect only its cell list and the likely sources. Count **all** cells from 1, ignoring execution counts. Use a Python format 4 notebook. Select nonempty code cells in increasing order, including needed imports and definitions. A standalone `%matplotlib inline` is tolerated. For shell commands, other magics, IPython state or a cell mixing long analysis with plotting, isolate the drawing statements in a separate script using the available results.

```sh
python scripts/pyfig.py cells paper.ipynb
python scripts/pyfig.py cells paper.ipynb --show 3 6
python scripts/pyfig.py freeze paper.ipynb --cells 3 6 --figure-index 2 --data trace.csv --out plot-b
```

Figure numbers are local to the selected code. Match the title, axes and save call to the request. A printed “Figure 4” may be the first Figure created. If several outputs are needed from an expensive run, freeze each live Figure into its own folder in that process. An index alone will not skip other code.

For a saved heatmap, identify what the two coordinate arrays represent. A 500 × 500 grid of values can have 501 × 501 **corners**. Keep those edges for `pcolormesh` with flat or automatic shading. Carry the original color limits, normalization, mask and colorbar label into the drawing function. Reuse the saved logarithms if the author already transformed the values.

## Recover a specific failure

| Symptom | Smallest useful action |
|---|---|
| Missing CSV, array, module or working directory | Resolve the exact relative path in the supplied project. Reuse an approved environment with the dependencies. If still missing, name the file or module and the affected panel. Never substitute demo values. |
| Incompatible plotting API, TeX or font | Use a separate drawing copy. Prefer the author's environment. If necessary, change only the obsolete call or use equivalent MathText. Preserve scientific notation and report any visual difference. |
| Wrong output or mixed source | Narrow the selected cells, builder or figure index. Do not treat an earlier preview as the requested output. |
| A series is flattened, grouped or unsupported | Use the final arrays and the adapter below. Keep the rest of the figure native. Disclose what remains grouped or rasterized. |
| No matching code or final data | A bitmap can be moved and resized as one image. Ask for the original drawing source and inputs if separate scientific objects are required. |

## Data contract

The SQLite file contains `panels(panel, title, xlabel, ylabel)` and `results(panel, series, field, dtype, shape, data, mask)`. The primary key is the panel, series and field. The series_info table maps panel and series IDs to artist gids, kind, label, x_unit and y_unit. Each blob is a NumPy .npy stream loaded with `allow_pickle=False`. Masked arrays have a second blob. The generated `make_figure(database="results.sqlite")` opens a read-only connection, loads panels by name, uses native Matplotlib calls and returns the Figure before any display or save. Always keep user inputs in the database. Titles, units, style, physical dimensions, fixed display limits and keys belong in the renderer.

## Manual adapter

For layered renderers, inspect the caller and its immediate data inputs before capture. If the drawing function only reads an SVG, camera-projected polygons or a bitmap, flag this before presenting a result as editable 3D. A deeper pass follows the source into the pre-projection arrays. Do not trigger training or analysis to recreate missing inputs.

Use `pyfigedit.from_spatial_data(paths={"track": xyz}, fields={"field": (points, vectors)}, cameras=cameras)` for time × particle × XYZ paths and N × 3 field arrays. A field can also be a list of records with `p` and `f`. Supply camera angles in degrees, with a projection of `ortho` or `persp`. Use `pyfigedit.vector_field` in a manual renderer to keep both origins and vector components in the portable database. For static Plotly scatter3d, cone, surface or indexed mesh3d data, use `pyfigedit.from_plotly_3d` and verify styling and framing. Freeze with `require_3d=["track", "field"]` when those panels must be rotatable.

When an artist or renderer is unsupported, extract the final arrays at the boundary from a separate adapter. In Plotly, map traces to subplots by xaxis and yaxis and export the final trace values. For a non-Python pipeline use its own trusted export of the final result tables. Rebuild only drawing calls in Matplotlib. A raster image alone is insufficient for exact reconstruction. Explain any visual-only parts.

Prefer a small drawing script followed by the ordinary freeze. For example, when a trusted export already contains final `time`, `mean` and `stderr` arrays in `summary.npz`, save this as a new `plot.py` and pass the NPZ as the input.

```python
def plot(time, mean, stderr):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(layout="constrained")
    ax.set_gid("signal")
    line, = ax.plot(time, mean, label="Mean", gid="signal.mean")
    ax.fill_between(time, mean - stderr, mean + stderr, color=line.get_color(),
                    alpha=0.2, label="±1 SE", gid="signal.band")
    ax.legend()
    return fig
```

Adapt the drawing to the **actual** semantics. Keep asymmetrical errors, gaps, scale types, secondary axes, units, shared color limits, image extent and origin. Preserve a linked error bar as `ax.errorbar` when the endpoints matter. Use individual lines or annotations for independently editable series and labels. A collection can remain a single object when only the group needs editing. Keep the original attribution and note any simplified display elements.

For a custom read-only schema or a renderer that cannot be frozen, the lower-level pair can also be built directly.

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
    res.plot(b["x"], b["y"], gid="residuals.difference")
    ax.legend()
    return fig
```

If the results are already in a clean SQLite schema, prefer a drawing function with named, parameterized read-only queries over converting them again. See the installed `pyfigedit/demos/panels.py`. Split restricted tables away from the shareable database.

## Verify

A successful `freeze` already includes a clean replay, numerical checks and native 3D camera checks. Stop there for a routine conversion. If an explicit audit is requested or a custom adapter bypasses the converter, compare the affected coordinates, masks, units and axes against the supplied source. Investigate specific warnings and report any remaining difference. Do not rerun expensive analysis to obtain a reference.
