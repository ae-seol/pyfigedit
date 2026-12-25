# PyFigEdit guide

[Easy start](../README.md#easy-start) · [한국어](guide.ko.md) · [Install or update](#install-from-this-repository)

Edit Matplotlib figures visually. Check the plotted data. Get a Python function back.

PyFigEdit opens a local browser editor. Its **Export → Function + DB** option separates an existing plotting pipeline into two files. `results.sqlite` holds the final plotted values by panel and series. `figure.py` defines a single `make_figure(database)` function that draws those values. An edit changes a copy of the Matplotlib Figure without rerunning the analysis.

![A page assembled from two source tabs](images/pyfigedit-page.png)

## Install from this repository

For a packaged installation, run `python -m pip install pyfigedit` in your plotting environment. [Try the browser playground](https://ae-seol.github.io/pyfigedit/) to edit a sample before installing.

For the local editor, follow the [Python quick start](../README.md#run-it-without-codex). From a complete checkout, `python install.py` creates a virtual environment and `python install.py --check` verifies it. In the editor, choose **Open** and select a trusted Python script or notebook and its input files.

### Edit a figure in Jupyter

From the repository folder, run `python -m pip install -e ".[tables]"` using the Python environment of your notebook kernel. If the notebook already has a Matplotlib Figure named `fig`, edit a copy without rerunning your analysis.

```python
import pyfigedit as pfe
editor = pfe.edit(fig)
```

Use `editor.get_figure()` to retrieve the edited copy, or choose **Export → Function + DB** to [reproduce the figure from Python and the saved data](#convert-an-existing-analysis).

### Export an editable Jupyter notebook

Choose **Export → Notebook + DB**. Extract the ZIP, keep `figure.ipynb` and `results.sqlite` together, and open the notebook in Jupyter. The previews are already visible. Run the import cell once, then run any panel's definition and example call, or choose **Run All**. The relative database path works when the kernel starts in the notebook folder. The [two-panel example](../examples/notebook/figure.ipynb) needs NumPy and Matplotlib. [Download both files](../examples/notebook/figure_notebook.zip).

Each subplot has a heading such as **Figure1.(a)**, its own plotting function and an output cell. Twin axes, child insets and colorbars stay with their plot. A linked page exports the plots in each source tab once. Choose **Function + DB** to reproduce the assembled page instead. Both exports use the last successful run. Check hidden series before sharing the database.

With a running Python editor, you can also export its primary tab directly. Use a new file name to keep an earlier export.

```python
from pathlib import Path
Path("figure_notebook.zip").write_bytes(editor.export_notebook())
```

The notebook rebuilds native 3D plots from their XYZ coordinates and camera settings. The saved preview is a flat image. For rotation in Jupyter, run the plotting cell with an interactive Matplotlib backend. A 2D projection cannot recover the missing depth.

### Precision in exported code

Geometry is shown to four decimal places. The renderer uses the source DPI, including deliberately fractional values. Where rounding would move a panel or change an axis limit, `view(...)` reads the original values from `results.sqlite`. Change a number in the call to override that coordinate. Keep the database beside the notebook or Python file. The original measurement arrays and 3D camera settings retain their precision.

For a Matplotlib `streamplot`, the export keeps the drawn paths, scalar colors and standard arrow endpoints. You can resize the figure without flattening the arrows into a bitmap. Keep the original vector field if you want to calculate new streamlines.

### Optional Codex integration

For both installation and updates, give Codex the [one-line request](../README.md#easy-start). Save your work and quit the editor before updating. To do it manually, download and review the [current installer](https://raw.githubusercontent.com/ae-seol/pyfigedit/main/install.py) in a temporary folder, then run these commands there.

```sh
python install.py --codex
python install.py --codex --check
```

The installer creates or updates a dedicated checkout, installs the editor in its `.venv`, installs the `pyfigedit` skill, and registers the local `pyfigedit@pyfigedit-local` plugin with the Codex CLI. Use a new Codex chat. Restart Codex if its tool list is stale. Keep the checkout in place. You can discard the temporary download.

To add just the skill, use `python install.py --skill` in the checkout. On systems where the Python command is `python3`, use that spelling throughout. Windows also has `Setup.cmd` and `PyFigEdit.cmd`. The prebuilt frontend needs no Node installation at runtime.

Requires Python 3.10 or later, a compatible Matplotlib 3.10 or 3.11 wheel and a browser. The plugin requires a Codex CLI with `plugin add` and `plugin marketplace add`. [Codex setup and troubleshooting](codex-skill.md) includes the CLI fallback.

### Where we've tested PyFigEdit

- **Windows 11** (Python 3.11.9) — We edited a figure, reopened a saved project and exported PNG and PDF files.
- **Ubuntu 22.04 LTS on WSL 2** (Python 3.10.12) — We opened a project saved on Windows and recreated the exported PNG from its Python code and data.
- **macOS** — We haven't tested on a Mac yet. We ran the Intel Mac version of Python 3.11.18 on Windows using [Darling in WSL 2](https://docs.darlinghq.org/wsl-build.html). We edited a two-panel figure and exported PNG and PDF files.

## Compose two panels

From the PyFigEdit folder, open the saved project shown above.

~~~sh
python launch.py examples/page/figure-1.pyfig.zip
~~~

Review the Trace and Map source tabs, then choose **Run linked figures** on the page. Double-click the map, select **Image 1** in Layers, then choose **3D surface**. Turn on **Camera** and drag the surface to rotate it. Switch back to **2D** or use **History** to revisit an earlier edit.

Hold the middle mouse button to activate **Pan (H)** even over objects, handles and 3D axes. Release to return to the previous tool. Scroll to zoom, then pause to redraw the visible area at higher resolution. Bitmap detail is limited by the original pixels.

### Label a measured point

Choose **Annotate → Point label** in a 2D Cartesian plot. Hold **Shift** near a line or scatter series to see a ring and the coordinates of the nearest visible sample. Keep Shift down and click to label that sample. Release Shift to label the cursor position instead.

Distance is measured on screen. To label a peak, check that the ring is on the desired sample. The toolbar magnet controls layout alignment separately.

### Edit a large figure in parts

Choose **Split by axes → One tab per axis** for a quick split. When there are more axes than available tabs, the automatic option groups them to fit. On a single plot with multiple objects, use **Split objects**. The editor opens the first source beside the linked page. Other sources render when you visit them.

For a grid, choose **One tab per row** to keep adjacent plots together. PyFigEdit groups the remaining axes by their visible positions. Check the numbered preview before creating the tabs. For staggered panels, drag to group them yourself. A shared figure legend stays on one source tab. **Exclude** leaves the selected objects in the original only.

For a custom legend built from separate `Line2D` objects in figure coordinates, click a stroke near its end or a marker at its center. Use **Marker → Border width** or **Position** for precise edits. Shift-click to move multiple objects together. These edits leave the plotted data in place. A regular Matplotlib legend retains its own controls.

1. Choose **Split by axes**. Start with **Tabs (0)** and drag from the preview margin around axes, titles, colorbars or legends. Use **+** to select individual objects or give each remaining axes its own tab. For individual series or legends on a single axes, choose **Open as windowed view** in Layers.
2. Include a floating title in a selection or drag it onto a panel or tab. Unassigned text stays on the page. Click × next to a label to return it to the page. **Reset groups** clears the group assignments.
3. **Create page and tabs** keeps the original, opens source tabs on the left and shows a linked page in the original layout on the right. Scroll the tab strip with the wheel. Each new source runs on first use. For a blank page turn off **Keep page layout**. On an existing page **Split by axes** opens the linked sources beside the page.
4. Select a legend and choose **Ungroup legend entries** or press **Ctrl+Shift+G**. Move or edit each key and its label together. **Entry font** controls label typefaces. Enter one family per line for individual labels.
5. **Ctrl+C** copies the selection as a transparent PNG, preserving relative positions. Text fields keep their usual copy behavior.

A split layout appears in one tab with a window count. Open another figure, then select the grouped tab to restore its views and divider positions. Choose **Layers → Open as windowed view** to reopen a closed view.

Choose **Merge → Merge edits into one figure** to apply the source edits and positions to the original objects. **Undo split** takes you back to the original. **Redo split** restores the tabs during this session. To keep the split layout and history on disk, **Save all** before rejoining. Use **Export → Function + DB** for changed source functions, extra panels or repeated placements.

Select a movable object and open **Properties → Precise position**. Use the figure origin or the corner or center of another object. Set a one-time offset in mm, pt or percent. Positive X moves right and positive Y moves down. **File → Close all tabs…** lets you save first or discard changes.

Click to pick a 3D path, point series or vector collection. Click again to cycle through overlapping objects. Drag to move a panel. Turn on **Camera** to rotate a 3D plot. Click **Camera** again or press Esc to move panels. Vector fields with known XYZ and UVW data support length, head ratio, anchor and normalization controls.

Choose Linear, Log or SymLog per dimension in **Axis limits**. Numeric 2D axes also support Logit and Asinh. Log shows positive values only. Use the linear threshold of SymLog around zero. Nonlinear 3D controls require a Matplotlib version that supports them. Large figures may take longer to redraw after a scale change.

### Check a 3D conversion

Projection warnings flag possible 2D artwork. Detection is heuristic. Give each required panel a unique gid and use `pyfigedit.freeze(fig, out="converted", require_3d=["walk", "field"])` to stop a conversion that loses one of those 3D panels. With `require_3d=True`, at least one native 3D axes must exist.

For deeper conversion, obtain XYZ tracks or positions and UVW vectors before projection, plus the cameras. Use `pyfigedit.from_spatial_data(paths=..., fields=..., cameras=...)` or a supported static Plotly 3D Figure. Check Plotly framing and styling after conversion. A flat drawing alone cannot determine the original depth.

![Viewing the saved energy–time map as a surface](images/pyfigedit-surface.png)

The [editable project](../examples/page/figure-1.pyfig.zip) includes the source tabs. Compare your edit with the [saved PDF](../examples/page/figure-1.pdf). **+** starts a blank page. Drag in another figure tab, choose a thumbnail, or use **Add panel**.

- **Ctrl+S** (Cmd+S on Mac) pins the current tab’s layout and preview in **History → Pinned**. The preview stays pinned even after 100 more edits. Choose the preview to restore the layout.
- **Save all tabs** downloads the project, staged files, edit history and pinned checkpoints. To share one figure, press **Ctrl+Shift+S** or choose **Save this tab**. Save before closing to keep your checkpoints.
- **Export** produces final artwork or a ZIP with the combined Python function and SQLite results. Use Preflight beside the grayscale control to preview a one- or two-column article with a caption.
- Drag across objects to select them. Ctrl/Cmd-drag starts a selection inside a plot. Use the menu beside the pointer to select only panel labels or only panels. Nudge with arrows (0.1 mm), Ctrl/Cmd+arrows (0.01 mm) or Shift+arrows (1 mm).

```python
import pyfigedit as pfe

# Use two Matplotlib figures you already have in memory.
page = pfe.assemble({"Trace": fig_a, "Map": fig_b}, out="paper.pyfig.zip", width=178)
pfe.edit(page)
```

[Page workflow and print sizes](publication.md) · [Combined renderer and database](../examples/page/figure-1_results.zip)

## Try a database-backed example

```sh
python launch.py --demo panels
```

Under **Data**, switch between **baseline** and **treated**. The two panels query different rows of the same database. Change a line or legend, then switch runs. The values change and the styles stay associated with the corresponding series. Open **History** to inspect or restore an edit. Use **File → Quit editor** to stop the server.

In Codex, ask for a paper figure based on a trusted script or final arrays, then say “Open this figure in the editor and send me its local link.” If the plugin has not loaded yet, `python launch.py link --demo panels` opens the editor and prints the private local URL.

To compare a second plot, ask “Add this plot as a new tab in the same window.” The agent passes the first private link as `window` to `open_figure`. Each tab keeps its own edits and undo history. The command-line equivalent is `python launch.py link second.py --window "<private link>"`. Keep the entire link private, including the part after `#`.

## Explore a published example

Choose **Examples → Code transfer → Research papers**. Select **Field sweep** and compare the two traces in **Original figure** and **Edited figure**. Under **Generated code**, choose **Jump to edits** to see which lines changed. **Try it yourself → Run edited** opens the edited plot. Undo once to restore the original. See the [five examples and their credits](../pyfigedit/DATA-NOTICES.md) before sharing a figure or its data.

For a notebook, choose **Open** with the notebook and its inputs. Select the cells you need and choose **Review Python** to inspect them in order. Only run code you trust. See [importing and editing data](workflow.md) for relative paths, variables and saving.

## Convert an existing analysis

```sh
python launch.py freeze analysis.py --entry plot --data measurements.npz --out paper-edit --open
```

For a reproducible local trial, use `python launch.py freeze examples/summary.py --out paper-edit --open`. The [analysis](../examples/summary.py) generates 64 traces. The [sample renderer](../examples/portable/figure.py) and [sample database](../examples/portable/results.sqlite) contain only the plotted summaries.

Use a new output folder. The converter runs the trusted script once, extracts native artists and replays the generated function against only the saved database. It checks the captured array digests. It never overwrites the source. An existing notebook Figure can skip execution of the original analysis entirely.

```python
import pyfigedit as pfe

script, db = pfe.freeze(fig, out="paper-edit")
session = pfe.edit(script, files=[db], block=False)
```

For use in your existing notebook, install this checkout in that environment with `python -m pip install -e ".[tables]"`. When recomputing an analysis would be expensive, use the in-memory Figure. Custom analysis imports must be available to the original Python interpreter.

```python
from figure import make_figure

fig = make_figure("results.sqlite")
fig.savefig("panel.pdf")
```

Run this from the output folder. Use **Edited function** for one source-based callable. With layout edits, the short copy may import `pyfigedit.apply_layout`. The Python API also exposes a standalone helper version through `session.get_code("function")` for supported single figures. The data remains separate in both cases.

## Use Python objects directly

```python
import matplotlib.pyplot as plt
import pyfigedit as pfe

data = {"panel_a": {"experiment": {
    "x": [0, 1, 2], "y": [1.2, 2.4, 1.7], "x_unit": "s", "y_unit": "mV"
}}}

def make_figure(data):
    fig, ax = plt.subplots()
    ax.set_gid("panel_a")
    series = data["panel_a"]["experiment"]
    ax.plot(series["x"], series["y"], gid="panel_a.experiment", label="Measured")
    ax.set(xlabel="Time (s)", ylabel="Voltage (mV)")
    ax.legend()
    pfe.bind_data(fig, data)
    return fig

editor = pfe.edit(make_figure, data, block=False)
```

Use `editor.get_code("paste")` after a successful run or `editor.apply_to(make_figure(other_data))` to apply the saved layout to a fresh Figure. For `viewer = pfe.edit(fig, block=False)`, `viewer.get_figure()` returns an edited copy. A live Figure alone does not contain the original analysis code.

For an existing PNG, JPEG or TIFF, use **Open**. Each image is a single layer. **3D surface** shows scalar values or pixel brightness as heights. Drag to move a panel. Turn on **Camera** to rotate a 3D plot. Click **Camera** again or press Esc to move panels. The camera controls use Matplotlib and add no runtime dependency.

## What is checked

- Explicit, unique artist IDs preserve the link when series move. Missing targets and ambiguous line reorders are skipped. Unit changes invalidate associated axes edits. Assign semantic IDs before converting and declare units explicitly when possible.
- Committed renders compare supported coordinate arrays and masks against the current run. The footer shows the number of checked series. A new dataset creates a new baseline.
- The comparisons do not validate the scientific analysis, establish the meaning of a label, or guarantee identical visual styling. Review axes, colors, annotations, fonts and uncertainty bands at the intended publication size.
- Common 3D curves, scatter points, surfaces and wireframes support camera edits. Custom transforms, polar projections, nested axes, contour sets and some legends may need an adapter. The [conversion guide](../skills/pyfigedit/references/authoring.md) explains how to extract final arrays from other libraries.

## Guides

[Workflow and data schema](workflow.md) · [Paper figures](publication.md) · [Fonts and styles](styles.md) · [Validation results](validation/README.md) · [Test your installation](testing.md)

Run only trusted code. Python runs with your account permissions. The server listens on `127.0.0.1`. Keep its link private. A frozen database includes plotted values, including hidden series and masked data buffers. Review them and any labels before redistribution.
