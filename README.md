# <img src="pyfigedit/static/mark.svg" width="42" align="absmiddle" alt=""> PyFigEdit

[![Version](https://img.shields.io/badge/version-v0.4.1-2563eb)](https://github.com/ae-seol/pyfigedit/releases/tag/v0.4.1)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy_Me_a_Coffee-FFDD00?logo=buymeacoffee&logoColor=181818)](https://buymeacoffee.com/ae_seol)
[한국어](README.ko.md)

Edit Matplotlib figures in your browser. Move a legend, change the axes or lay out a paper figure. Export the result as a PDF or get a Python function and the plotted values back together.

**Install or update with Codex**

~~~text
Download only the latest install.py from https://github.com/ae-seol/pyfigedit (main) to a temporary folder, review it, then run python install.py --codex to install or update PyFigEdit.
~~~

Send the same line again to update the editor, plugin and skill in place, including version 0.4.0. Save your work and quit the editor first. You need Git, Python 3.10+ and the Codex CLI. [How updates work](docs/codex-skill.md#updates).

In a new chat, ask Codex to open the included `examples/page/figure-1.pyfig.zip` in PyFigEdit. You can also [run it without Codex](#run-it-without-codex).

![A time trace and an energy–time map from two editable tabs on a 178 mm page](docs/images/pyfigedit-page.png)

[Editable project](examples/page/figure-1.pyfig.zip) · [PDF](examples/page/figure-1.pdf) · [Python + SQLite](examples/page/figure-1_results.zip)

Review the **Trace** and **Map** tabs, then click **Run linked figures** on the page. Double-click the heatmap to open its source. Select **Image 1** in Layers, switch to **3D surface**, and drag to rotate the view.

- **Save** keeps an editable project with its history. **Export → Function + DB** gives you `figure.py` and `results.sqlite` so you can redraw the figure without rerunning the analysis.
- **Examples** includes 24 plots, seven of them in 3D. In **Code transfer**, compare five published examples with edited versions and inspect the generated code.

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
