# From analysis to editable results

Open a data file to build a new plot, open your Python if you need the analysis, or freeze a rendered figure to work with its final results. Each route uses a disposable renderer process and a local browser session.

## Start with your measurements

Choose **Open** or drop a CSV, TSV, TXT, DAT, SQLite, NPY or NPZ file onto the editor. You can also use `python launch.py measurements.csv` or `pyfigedit.edit("measurements.csv")`. The Plot data dialog works on a private copy. Cancel leaves the earlier plot untouched. The first import replaces a lone untouched starter example. Edited figures and other tabs stay open.

1. Choose the table or array and check the first five rows. A header switch is available for text files. Check the suggested fields, units and grouping against your experiment.
2. For a time series choose X and one or more Y columns. **Separate series** splits samples by an identifier such as specimen. **Filter rows** selects one group. Select a single Y column to enable symmetric **Y error**. Use **Every** under Marker for sparse markers without dropping observations.
3. A scalar field can be a heatmap, contours, a 3D surface or 3D contours. For an array of shape (rows, columns), choose a monotonic X vector of length columns and a Y vector of length rows. Index uses zero-based positions. Three equally long vectors can be plotted as 3D scatter.
4. Pick a standard width, 86 mm for one column or 178 mm for two columns. Check the target journal's actual dimensions in Preflight. A sampled preview reduces display cost. **Create figure** keeps the complete selected arrays. Large surfaces can use fewer displayed faces. Camera and axis cropping preserve the underlying grid.
5. On a blank page choose **Import** and **Create & place** to insert a linked panel. To use data with a Python script, select the script and its files together, or choose **Data → Add files**. Review the source before **Run**. A missing file hint can match a literal file name or default parameter. A computed path may require the working directory or an explicit argument.

The direct route reads ordinary SQLite tables, real numeric NumPy arrays and numeric text columns. It supports up to 512 fields, 24 plotted series and groups with up to 40 distinct values. Object arrays, complex-valued measurements, custom queries and spreadsheet transformations need a trusted loader. Missing values break the line. A new direct plot keeps the selected values, file name, table, mapping and any source credits. Keep the original data separately to analyse other rows.

## Bring a plotting notebook

In the browser, choose **Open** and select a Jupyter Python notebook (`.ipynb` in format 4) together with the data files for the plot. Select the cells for the imports, data loading and figure, then choose **Review Python**. Check the resulting source before clicking **Run**. The notebook stays on your computer. PyFigEdit keeps a Python copy of the selected cells in document order and omits Markdown, cell outputs and kernel state. IPython display directives are commented in the copy. Cells with shell commands or other notebook magics require a plain Python version.

Use files with distinct names. If the code reads `results/measurements.csv`, attaching `measurements.csv` lets PyFigEdit recreate that path in the temporary run folder. This works for simple, relative file names in supported loaders such as `read_csv` and `loadtxt`. The mapping is shown alongside the source. For ambiguous names, computed paths or parent directories, use a working directory containing the original file structure. This folder is not copied into a project.

Python dependencies, installed fonts and external LaTeX packages must be available to the Python environment running the figure. Notebooks can execute arbitrary code with your permissions. Review any imports, paths and analysis steps before running them.

## Run a published Matplotlib script

Open **Examples → Code transfer** from the toolbar or **File** menu. The five entries under **Research papers** use unmodified Python files from the listed authors. The existing **Two-line tutorial** is a PyFigEdit drawing made with published measurements. The 24 numbered examples, including the Research data filter, also use PyFigEdit code.

1. **Original code** shows the author file, the selected inputs and any environment setup. Use **Expand code** or **Wrap lines** to read longer scripts. **Original + data** downloads the exact script, data and notices. You can also open that ZIP directly for review.
2. **Original figure** shows the plot from that script. The editor intercepts show and save calls to avoid opening another window or overwriting files. Click the image to inspect it at its original pixel size.
3. **Edited figure** places both renderings next to a table of changes. **Run edited** starts an editable tab with the original script and one undo step. Use Ctrl+Z to recover the original drawing and Ctrl+Shift+Z to reapply the edits.
4. **Generated code** shows the exported function. **Jump to edits** locates its display changes. **Run generated** replays it from the bundled SQLite file. **Function + DB** downloads both files. To run outside the editor, extract the pair into one directory and use Python with NumPy and Matplotlib there.

```python
from figure import make_figure

fig = make_figure("results.sqlite")
fig.savefig("edited.pdf", bbox_inches="tight")
```

5. **Try it yourself** offers a specific edit for each paper. Use **Run original** or **Run edited**, adjust an object under Properties, then use **Export**. **Run generated** starts from the portable Python function and SQLite data. The Edited function panel reflects the active tab's current result.

Expand a measurement in **Layers** to edit its error stroke or cap size independently. **Match error bar and cap colors** applies the next color edit to the same series. It starts unchecked when the author chose a distinct color for the errors. Measurements with the same unique label in several panels can also share line color and width. For matching bar series in panels with a shared legend, **Match fill across panels** updates the series in one undo step. Uncheck it to customize one panel.

**Expand comparison** shows both versions at a larger scale. **Jump to edits** in the generated code and in the Edited function drawer takes you to the drawing changes. During an artwork export, the progress card shows elapsed time and completed drawing operations. **Cancel export** stops at the next drawing step without closing the figure or its data. An active external LaTeX command may need to finish first.

The OSeaIce example restores seven absolute input paths and two tick-selection parameters from the companion script using a separate binding. The nucleosynthesis example recreates a relative data directory. The erbium script requires pandas. All three setup notes are available in the viewer. Open **Sources & licenses** for paper authors, DOI, files, applicable terms, changes and downloadable attribution. Keep the applicable notices with any copies or adaptations. The full list is in [DATA-NOTICES.md](../pyfigedit/DATA-NOTICES.md).

## What happens at each step

1. **Run** compiles trusted code in a worker, stages input files and resolves arguments. With `pfe.edit(fn, x, y)`, the function source and relevant imports and helpers are recovered when inspectable. Runtime objects are passed privately. File and script entry points are also supported. A live Figure can be copied directly.
2. **Freeze** walks supported Matplotlib artists. The new renderer contains plotting calls, IDs, display settings and a read-only SQL loader. It excludes the original preprocessing. The data lives in `results.sqlite`. The pair is replayed in another worker and its supported data arrays are compared before the output directory is committed.
3. **Edit** changes a copy of the Figure. Python and database loaders run on an explicit source run. Ordinary style and layout edits operate on the cached result. The footer counts checked series.
4. **Reuse** reopens a project with its editable settings or passes a replacement database to `make_figure`. **History** keeps up to 100 recent steps and eight recent previews. A new edit after undo clears the redo branch. **Pinned** checkpoints and their previews are independent of both limits and remain available after branching.

## Data model

| SQLite table | Meaning |
|---|---|
| `panels` | Unique panel ID, title and displayed axis labels |
| `series_info` | Panel and series, unique artist ID, kind, label, X and Y units |
| `results` | One row for each panel, series and field. Dtype, shape, NumPy array payload and optional mask |
| `import_info` | Selection and original field names for plots created from data |
| `measurements` | Selected values in ordinary columns, including group or filter values. One record per grid coordinate for a matrix |
| `plot_points` | Optional stacked numeric line and scatter values by panel, series and sample index |

Gallery examples share the first three tables, with one database for each tab. **pyfigedit.load_results(path)** returns a dictionary indexed by panel, series and field. Use **pyfigedit.save_results(new_path, panels)** to combine final arrays from different input sources. For a data plot, `measurements` is included automatically up to 100,000 selected points. Use **Export → SQLite data** to request readable rows explicitly for larger selections. Missing values appear as SQL NULL. The exact arrays are available in `results`. A script can also use a custom query and input loaders installed in its Python environment.

Read a result directly from a database in your own code.

```python
from contextlib import closing
from io import BytesIO
from pathlib import Path
import sqlite3
import numpy as np

with closing(sqlite3.connect(Path("results.sqlite").resolve().as_uri()+"?mode=ro", uri=True)) as db:
    for panel, series, field, blob, mask in db.execute(
        "SELECT panel, series, field, data, mask FROM results ORDER BY panel, series, field"
    ):
        values = np.load(BytesIO(blob), allow_pickle=False)
        if mask is not None:
            values = np.ma.array(values, mask=np.load(BytesIO(mask), allow_pickle=False))
        print(panel, series, field, values.shape)
```

For common uncertainty bands `y1` and `y2` are the actual plotted boundaries. General polygons retain their vertices. The original statistical estimator or its meaning cannot be inferred from geometry. A fitted line retains the plotted samples. A histogram retains its bars or steps. Use a [custom adapter](../skills/pyfigedit/references/authoring.md) to preserve additional summary fields when needed.

## Stable links

Name axes with `ax.set_gid("panel_a")` and the series with `gid="panel_a.experiment"`. IDs must stay unique and keep their scientific meaning. Use `pfe.bind_data(fig, data)` for a strict XY check against a nested dictionary. It checks the target panel, coordinates, masks and units. All series bound to one axes must use the same dimensions.

On reload the renderer checks expected keys, artist types and unit metadata. Missing or incompatible inputs stop that run. In ordinary projects, explicit units or trailing unit strings such as `Time (s)` help invalidate changed axes. A mislabeled source cannot be detected automatically. For unnamed or repeated line labels, an ambiguous data fingerprint can invalidate a previously applied style. Choose explicit IDs before moving between experiments.

The data check compares SHA-256 fingerprints of supported numeric fields on each committed render. It excludes marker style, color, transforms, labels and overlays. Replay compares the collection of numerical fingerprints. It does not verify every custom Matplotlib object or establish which material a sample represents.

## Files and variables

Use the **Data** tab to add a CSV, TSV, JSON, NPY, NPZ, image or database. A file stem or NPZ key binds to the same Python parameter. `sample_path` supplies the path of `sample.csv`. `data_dir` refers to the run folder. For another parameter use an argument such as `{"database": "$runs_path"}`. SQLite readers should open the staged file in read-only mode. An adapter that needs a custom module or external file must have access to it in its own environment.

**Replace results database** stages a new `results.sqlite` for the current renderer. Select **Keep edits on rerun** to preserve compatible edits. Keep a saved project before testing a substantially different dataset.

## Output choices

- **Pin checkpoint** (Ctrl+S or Cmd+S) keeps the active tab’s layout and preview in **History → Pinned**. Choose a preview to restore that layout on the current data. Undo can reverse the restoration. The checkpoint contains presentation settings and a thumbnail. It does not copy previous Python code or data. Use **Save** before closing if you want to keep checkpoints.
- **Save** downloads a dated `.pyfig.zip` with code, staged inputs, arguments, edits, captions, history and pinned checkpoints. In a mixed workspace with a Code transfer example, **Save tab** downloads only the active tab and its linked sources. Otherwise Save includes all tabs. **Ctrl+Shift+S** downloads just the active tab and its linked sources. **Save options** lets you choose the scope. **Save as…** lets you name the archive and review included tabs. Direct plots stage only the selected results database. Review trusted code and click Run to edit after reopening.
- **Export → Figure** writes artwork. PDF, SVG and EPS keep vector objects scalable. DPI controls embedded raster layers. PNG and TIFF dimensions depend on DPI and print size.
- **Export → SQLite data** downloads the plotted data by itself. A script-based drawing can supply ordinary XY and XYZ rows for numeric lines and scatter. A custom analysis may require an adapter to preserve its original domain schema.
- **Export → Function + DB** writes a ZIP with `figure.py` and `results.sqlite`. Unzip both files together and call `make_figure()`. Native imports keep the original selected grid even when the camera or limits change. Reopening this ZIP starts a new history with the exported appearance as its starting point. The editor remembers up to four recent ZIP previews locally during the session. Use a project to retain edit history. Composite pages can require PyFigEdit.
- **Edited function** starts with Portable code when available. This includes the display edits and uses the original inputs and Python dependencies. Compact can require PyFigEdit. The Python API also offers `session.layout`, `session.apply_to(new_figure)` and `session.get_code("function")`.

## Images and 3D

Open a PNG, JPEG, TIFF or WebP directly as one image. Text and series inside the pixels cannot be recovered. Use original Matplotlib code or a live Figure for object-level editing. In Properties choose **3D surface** on a scalar map. Image values or mesh cell centers supply the displayed heights. On RGB images the height is the weighted brightness, not physical depth. Selecting 2D restores the original map.

Select a 3D view and turn the ball under Camera. Drag its outer ring to adjust roll. Use the preset views, numeric controls or **Drag on plot to rotate**. Alt-drag repositions a panel. The browser renders a bounded preview using WebGL or Canvas while the camera moves. Release to commit one Matplotlib drawing. Escape cancels the motion. The mesh selector limits the grid resolution of a derived surface. The results database retains the source array. The editor checks native XYZ samples, faces, contour vertices, path breaks and levels before accepting an edit.

Press **D** for **Axis limits**. A 2D panel has X and Y. A 3D panel also has Z, including a height map created from an image. For an object with hidden axes, check **Show XYZ axes**. Enter two distinct limits in either order. **Fit all XYZ** uses all visible data. To set Z using only the visible region, enter X and Y first and choose **Fit visible X / Y** for Z. Only one dimension can depend on the other visible ranges at a time. A new dependent fit keeps the previous interval fixed. For the Wave interference example, X from −3 to 2 and Y from 2 to 3 give Z approximately −0.554 to 0.624 with 5% margins. **Restore source** removes the edited ranges. The color scale remains independent.

In Properties, **Line style** and **Shape** show the actual patterns beside their names. Choose with a click or use arrow keys and Enter. Escape closes the list. These controls and color maps also work in a detached window.

![Surface controls](images/pyfigedit-surface.png)

## Previews, review and privacy

A page uses the last committed thumbnail of each source during editing. Export requests the native drawings. PDF and SVG preserve vectors where the source was vector. Raster inputs stay raster. Page EPS uses raster panel content. The per-panel measurement checks compare each source digest during combined code replay.

Reopening a project shows source for review and can display saved panel previews. Click Run only for trusted code. A page’s Run linked figures command executes its linked drawing sources. Freeze expensive analyses first. Project files may contain research inputs, earlier labels and code. Review them before sharing. Keep the local link private and stop the server with **File → Quit editor**.
