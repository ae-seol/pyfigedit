# <img src="pyfigedit/static/mark.svg" width="42" align="absmiddle" alt=""> PyFigEdit

[![Latest release](https://img.shields.io/github/v/release/ae-seol/pyfigedit?label=release&color=2563eb)](https://github.com/ae-seol/pyfigedit/releases/latest)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy_Me_a_Coffee-FFDD00?logo=buymeacoffee&logoColor=181818)](https://buymeacoffee.com/ae_seol)
[한국어](README.ko.md)

**Edit existing Matplotlib figures. Export reproducible Python code.**

Drag a legend, adjust axis limits, or click a curve to change its line style. PyFigEdit is an interactive Matplotlib figure editor with a local GUI for Python scripts and Jupyter notebooks. Export the edited plotting function and its data while keeping your original script intact.

**Already have a figure in Jupyter?** [Install PyFigEdit in the same Python environment](docs/guide.md#edit-a-figure-in-jupyter), then open your existing `fig` object.

~~~python
import pyfigedit as pfe
editor = pfe.edit(fig)
~~~

![PyFigEdit open in a browser with a time trace and an energy–time map on one page](docs/images/pyfigedit-page.png)

<a name="run-it-without-codex"></a>

## Run locally with Python

Use Python 3.10+ and a browser. Codex is optional. Substitute `python3` if needed.

~~~sh
git clone https://github.com/ae-seol/pyfigedit.git
cd pyfigedit
python install.py
python launch.py --demo measurements
~~~

To edit your own plot, choose **Open** and select your script or notebook with its input files. Review Python before running it and keep the local link private. [Platform checks](docs/guide.md#where-weve-tested-pyfigedit)

## Edit and export

**Editing a multi-panel figure?** Double-click a panel to open its source. Use **Split by axes** to edit a row or axis in its own tab, then **Merge** the changes. For custom legend keys, click a line end or its center marker.

Try one of the 24 plots in **File → Examples**. Start with **Traces** for 2D or **Wave interference** for 3D.

**Export → Function + DB** gives you a ZIP containing `figure.py` and `results.sqlite`. Run the plotting function with the saved data to reproduce your edits. [Python example](docs/guide.md#convert-an-existing-analysis)

**Ctrl+S** pins the current layout and preview in **History** without a download. Use **Save** to keep them in a `.pyfig.zip` project. **Export** creates a PDF, SVG or PNG.

## Use the Codex plugin (optional)

Send this request to Codex to install or update the editor, [skill](skills/pyfigedit/SKILL.md) and plugin.

~~~text
Install https://github.com/ae-seol/pyfigedit
~~~

To update, save your work, quit the editor and send the same line again. [How updates work](docs/codex-skill.md#updates)

<details>
<summary>Installation steps for Codex</summary>

Follow [AGENTS.md](AGENTS.md) for both first installs and updates. Review the latest [install.py](https://github.com/ae-seol/pyfigedit/blob/main/install.py) from main in a temporary folder and run `python install.py --codex` there. The installer finds the existing editor, plugin and skill. Requires Git, Python 3.10+ and the Codex CLI.

</details>

### Make an AI-generated plot editable

Ask Codex in the project where you created `figure.png`, or attach the original plotting code and data. A PNG alone doesn't contain editable curves or axes.

> Make the plot in `figure.png` editable in PyFigEdit using the original code and data. I want to move the legend and change line styles myself. Keep any 3D plots rotatable.

**3D looks flat?** A 2D projection loses depth. Ask Codex to “find the original XYZ coordinates and camera settings and rebuild this panel in 3D.”

[Guide](docs/guide.md) · [Codex setup](docs/codex-skill.md) · [Sources and licenses](pyfigedit/DATA-NOTICES.md) · [Test coverage](docs/validation/README.md)
