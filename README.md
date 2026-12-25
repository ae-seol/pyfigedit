# <img src="pyfigedit/static/mark.svg" width="42" align="absmiddle" alt=""> PyFigEdit

[![Buy Me a Coffee](https://img.shields.io/badge/Buy_Me_a_Coffee-FFDD00?logo=buymeacoffee&logoColor=181818)](https://buymeacoffee.com/ae_seol)
[한국어](README.ko.md) · [Documentation](https://ae-seol.github.io/pyfigedit/#guides) · [Install or update](https://ae-seol.github.io/pyfigedit/install/) · [▶ Watch the demo (2:31)](https://ae-seol.github.io/pyfigedit/demo/pyfigedit.mp4)

**Edit existing Matplotlib figures. Export reproducible Python code.**

Drag a legend, adjust axis limits, or click a line to change its style. PyFigEdit is an interactive Matplotlib figure editor with a local GUI for Python scripts and Jupyter notebooks. Your original script stays intact.

**[Try it in your browser →](https://ae-seol.github.io/pyfigedit/)** Edit a sample plot, run the generated Matplotlib code, or download the Python file. No installation required.

## Easy start

**1. Ask your agent to install PyFigEdit.** Use any coding agent with local terminal access. For the [Python package](https://pypi.org/project/pyfigedit/) alone, run `python -m pip install pyfigedit`.

~~~text
Install https://github.com/ae-seol/pyfigedit
~~~

**2. Make your plot editable.** Ask in the original project or attach the plotting code and data. Replace `figure.png` in this [example prompt](https://ae-seol.github.io/pyfigedit/ai-generated-plots/) with your file name.

~~~text
Use the Python code and data behind figure.png to open it in PyFigEdit. I want to edit the curves, axes and legend myself.
~~~

**3D looks flat?** Use the original XYZ data and camera settings. A PNG or a plot already projected into 2D has no depth to rotate.

**Already have a figure in Jupyter?** [Install in the notebook environment](https://ae-seol.github.io/pyfigedit/install/), then open your existing Matplotlib `fig`. Native 3D axes keep their depth.

~~~python
import pyfigedit as pfe
editor = pfe.edit(fig)
~~~

**Export → Notebook + DB** creates a Jupyter notebook with a plotting function and an inline figure for each panel. [Preview the example](examples/notebook/figure.ipynb) · [Download the notebook and data](examples/notebook/figure_notebook.zip)

<a href="https://ae-seol.github.io/pyfigedit/demo/pyfigedit.mp4">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="https://raw.githubusercontent.com/ae-seol/pyfigedit/main/docs/images/pyfigedit-page.png">
    <img src="https://ae-seol.github.io/pyfigedit/demo/preview.webp" alt="Watch the PyFigEdit demo. Change a plot style and drag the legend above the curves.">
  </picture>
</a>

[▶ Watch the full demo](https://ae-seol.github.io/pyfigedit/demo/pyfigedit.mp4) · 2:31 · 1080p · [Video credits](https://github.com/ae-seol/pyfigedit/blob/gh-pages/demo/credits.md)

**Save** keeps an editable project. **Export → Function + DB** gives you a Python function and the plotted data to [reproduce the edited figure](docs/guide.md#convert-an-existing-analysis). You can also export PDF, SVG or PNG.

<a name="run-it-without-codex"></a>

<details>
<summary><strong>Run locally with Python</strong></summary>

Use Python 3.10+ and a browser. No agent or Codex plugin is required. Use `python3` if needed.

~~~sh
git clone https://github.com/ae-seol/pyfigedit.git
cd pyfigedit
python install.py
python launch.py --demo measurements
~~~

Choose **Open** to load your script or notebook with its inputs. Review Python before running it and keep the local link private. Try any of the 24 plots in **File → Examples**.

</details>

<details>
<summary><strong>Installation steps for Codex</strong></summary>

The optional plugin and [skill](skills/pyfigedit/SKILL.md) require Git, Python 3.10+ and the Codex CLI. Save your work and quit PyFigEdit before updating. Codex follows [AGENTS.md](AGENTS.md) and checks the latest installer on `main` in a temporary folder. [Update instructions](docs/codex-skill.md#updates)

</details>

[Platform checks](docs/guide.md#where-weve-tested-pyfigedit) · [Sources and licenses](pyfigedit/DATA-NOTICES.md) · [Test coverage](docs/validation/README.md)
