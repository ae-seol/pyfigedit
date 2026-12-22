# <img src="pyfigedit/static/mark.svg" width="42" align="absmiddle" alt=""> PyFigEdit

[![Version](https://img.shields.io/badge/version-v0.4.1-2563eb)](https://github.com/ae-seol/pyfigedit/releases/tag/v0.4.1)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy_Me_a_Coffee-FFDD00?logo=buymeacoffee&logoColor=181818)](https://buymeacoffee.com/ae_seol)
[한국어](README.ko.md)

**Want to move the legend on an AI-generated plot without another prompt?**<br>
PyFigEdit is a Matplotlib figure editor and Codex plugin. Drag the legend, adjust axis limits or recolor a single line, then export the updated Python code and data.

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

Attach your figure in a new Codex chat and ask

> Transfer figure.png and open PyFigEdit.

A PNG opens as one image layer. Attach the plotting code and data too if you want to edit individual curves, legends, or 3D cameras.

<details>
<summary>Which transfers have been tested?</summary>

- PNG artwork as an image layer, with layout and export controls.
- Python and Matplotlib figures with linked data, insets, multiple legends and editable subplots.
- 3D paths and nonuniform vector fields built from XYZ coordinates, vector components and camera settings.
- Saved projects and multi-tab pages, including edits and reopening on Windows and Ubuntu under WSL.

For a drawing that already contains a 2D projection, include the numeric results from before projection. See the [conversion guide](skills/pyfigedit/references/authoring.md).

</details>

Try the included `examples/page/figure-1.pyfig.zip` or [run it without Codex](#run-it-without-codex).

![A time trace and an energy–time map from two editable tabs on a 178 mm page](docs/images/pyfigedit-page.png)

[Editable project](examples/page/figure-1.pyfig.zip) · [PDF](examples/page/figure-1.pdf) · [Python + SQLite](examples/page/figure-1_results.zip)

Review the **Trace** and **Map** tabs, then click **Run linked figures** on the page. Double-click the heatmap to open its source. Select **Image 1** in Layers, switch to **3D surface**, then turn on **Camera** to rotate the view.

- **Save** keeps an editable project with its history. **Export → Function + DB** gives you `figure.py` and `results.sqlite` so you can redraw the figure without rerunning the analysis.
- **File → Examples** includes 24 plots, seven of them in 3D. In **Code transfer**, compare five published examples with edited versions and inspect the generated code.

## Run it without Codex

Use Python 3.10+ and a browser. If your Python command is `python3`, use it below.

~~~sh
git clone https://github.com/ae-seol/pyfigedit.git
cd pyfigedit
python install.py
python launch.py examples/page/figure-1.pyfig.zip
~~~

The editor runs on your computer. Keep its local link private and review Python before running it. Tested on Windows and Ubuntu 22.04 under WSL 2. We checked macOS compatibility without a physical Mac or Safari.

[Guide](docs/guide.md) · [Codex setup](docs/codex-skill.md) · [Download examples](https://github.com/ae-seol/pyfigedit/releases/download/v0.4.1/PyFigEdit-examples-24.zip) · [Sources and licenses](pyfigedit/DATA-NOTICES.md) · [Test coverage](docs/validation/README.md)
