# <img src="pyfigedit/static/mark.svg" width="42" align="absmiddle" alt=""> PyFigEdit

[![Latest release](https://img.shields.io/github/v/release/ae-seol/pyfigedit?label=release&color=2563eb)](https://github.com/ae-seol/pyfigedit/releases/latest)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy_Me_a_Coffee-FFDD00?logo=buymeacoffee&logoColor=181818)](https://buymeacoffee.com/ae_seol)
[한국어](README.ko.md)

**Edit AI-generated plots by hand. Export Python code that reproduces your edits.**<br>
PyFigEdit is an interactive Matplotlib figure editor and Codex plugin. Start with a Python script or Jupyter notebook, adjust curves and axes with your mouse, rotate 3D plots, and assemble multi-panel figures for publication.

**Working with multiple panels?** Click a curve or axis directly on the full canvas. PyFigEdit reuses unchanged panels while you edit supported 2D grids. For more room, use **Split by axes** to open a row or axis in its own tab, then **Merge** your changes.

**Install or update with Codex**

~~~text
Install https://github.com/ae-seol/pyfigedit
~~~

To update, save your work, quit the editor and send the same line again. [How updates work](docs/codex-skill.md#updates)

<details>
<summary>Installation steps for Codex</summary>

Follow [AGENTS.md](AGENTS.md) for both first installs and updates. Review the latest [install.py](https://github.com/ae-seol/pyfigedit/blob/main/install.py) from main in a temporary folder and run `python install.py --codex` there. The installer finds the existing editor, plugin and skill. Requires Git, Python 3.10+ and the Codex CLI.

</details>

## How to use

Ask Codex in the project where you created `figure.png`, or attach the plotting code and data in a new chat.

> Transfer the code and data behind `figure.png` to PyFigEdit. Open it with editable curves, axes, legends and panels, and keep any 3D plots rotatable.

**3D looks flat?** A 2D projection loses depth. Ask Codex to “find the original XYZ coordinates and camera settings and rebuild this panel in 3D.”

![PyFigEdit open in a browser with a time trace and an energy–time map on one page](docs/images/pyfigedit-page.png)

**Edit it your way.** Click a curve to style it, drag a legend or double-click a panel to open its source. For hand-drawn legend keys, click a line end or the marker at its center.

Try one of the 24 plots in **File → Examples**. Start with **Traces** for 2D or **Wave interference** for 3D.

## How it works

Codex uses the [PyFigEdit skill](skills/pyfigedit/SKILL.md) to open trusted plotting code and data directly as editable objects in your browser. Ask for “files only” to get a verified plotting function (`figure.py`) and its data (`results.sqlite`) without opening the editor. **Function + DB** bundles the pair in a ZIP.

**Ctrl+S** pins the current layout and preview in **History** without a download. Use **Save** to keep them in a `.pyfig.zip` project. **Export** creates a PDF, SVG or PNG, or gives you the edited code and data through **Function + DB**.

<a name="run-it-without-codex"></a>

<details>
<summary><strong>Run it without Codex</strong></summary>

Use Python 3.10+ and a browser. If your Python command is `python3`, use it below.

~~~sh
git clone https://github.com/ae-seol/pyfigedit.git
cd pyfigedit
python install.py
python launch.py --demo measurements
~~~

The editor runs on your computer. Keep its local link private and review Python before running it. Tested on Windows and Ubuntu 22.04 under WSL 2. We checked macOS compatibility without a physical Mac or Safari.

</details>

[Guide](docs/guide.md) · [Codex setup](docs/codex-skill.md) · [Sources and licenses](pyfigedit/DATA-NOTICES.md) · [Test coverage](docs/validation/README.md)
