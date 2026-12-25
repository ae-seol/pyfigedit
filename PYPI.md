# PyFigEdit — Interactive Matplotlib figure editor

Move a legend, click a curve to change its color or line style, and adjust axis limits in a local browser. Open an existing Matplotlib figure from a Python script or Jupyter notebook. Export reproducible Python code with the plotted data, or save a notebook with one plotting function per panel.

**[Try the interactive examples](https://ae-seol.github.io/pyfigedit/)** · [Documentation](https://ae-seol.github.io/pyfigedit/#guides) · [Source code](https://github.com/ae-seol/pyfigedit)

## Install and try a figure

Python 3.10 or newer and a browser are required. The editor runs on your computer. No coding agent or plugin is required.

```sh
python -m pip install pyfigedit
python -m pyfigedit --demo measurements
```

## Edit a Matplotlib plot in Python or Jupyter

If you already have a figure named `fig`, use `editor = pfe.edit(fig)`. The editor uses a copy, so it can change the presentation without rerunning your analysis.

```python
import matplotlib.pyplot as plt
import pyfigedit as pfe

fig, ax = plt.subplots()
ax.plot([0, 1, 2, 3], [1, 4, 2, 5], label="Response")
ax.set(xlabel="Time (s)", ylabel="Signal")
ax.legend()
editor = pfe.edit(fig)
```

After editing, use `edited = editor.get_figure()` in the same session to get a Matplotlib figure back. In a script, close the editor to resume execution.

## Save and reproduce your work

- **Save** keeps an editable project you can reopen.
- **Export → Function + DB** creates a plotting function and SQLite database containing the plotted values.
- **Export → Notebook + DB** creates a Jupyter notebook with runnable cells and inline previews. Keep the notebook and database together. [Download a two-panel example](https://raw.githubusercontent.com/ae-seol/pyfigedit/main/examples/notebook/figure_notebook.zip).
- **Export** also supports publication formats including PDF, SVG and PNG.

Use the original plotting code and data for an [AI-generated plot](https://ae-seol.github.io/pyfigedit/ai-generated-plots/). A PNG alone does not contain curves or depth. [Native 3D plots](https://ae-seol.github.io/pyfigedit/3d-plots/) retain their XYZ values and camera. Some custom artists require a drawing adapter.

Review scripts and notebook cells before running them. Project archives may include source files and data. Keep local editor links private.

[Full guide](https://github.com/ae-seol/pyfigedit/blob/main/docs/guide.md) · [Data credits and third-party notices](https://github.com/ae-seol/pyfigedit/blob/main/pyfigedit/DATA-NOTICES.md)
