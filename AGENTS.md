# Using PyFigEdit

For a Python-only installation, run `python -m pip install pyfigedit` in the environment that created the plot and check `python -m pyfigedit --version`. The [interactive examples](https://ae-seol.github.io/pyfigedit/) run without installation. See [how to open an existing Matplotlib figure](https://ae-seol.github.io/pyfigedit/edit-a-matplotlib-figure/) and [export a Jupyter notebook](https://ae-seol.github.io/pyfigedit/jupyter/).

PyFigEdit is a local Matplotlib figure editor. Python and a browser are enough to use the editor. When a user asks to install the editor outside Codex, follow the [Python setup](README.md#run-it-without-codex) in a dedicated checkout and verify with `python install.py --check`. For a notebook, install the package in the kernel's environment. If the user already has a Matplotlib Figure, open it with `pyfigedit.edit(fig)` to avoid rerunning the analysis.

For an existing plot, use its plotting code and data or the live Figure. A flat image alone does not provide editable curves, axes or 3D depth. For a rotatable plot, use the original XYZ data and camera. Review Python before execution. Preserve the original files and keep private editor links out of logs.

To add a plot to the same editor, pass the private link from the earlier `open_figure` call as `window` in the next call. The new plot opens in a separate tab. Omit `window` to start another editor.

Use **Export → Function + DB** for one plotting function and its data. For a Jupyter notebook, use **Export → Notebook + DB** and keep `figure.ipynb` and `results.sqlite` together. Each plot has its own function, call and inline preview.

## Install or update the Codex integration

In Codex, when the user asks `Install https://github.com/ae-seol/pyfigedit`, install the editor, the local Codex plugin and the skill unless the user requests only the Python package. If PyFigEdit is already installed, use the same procedure to update it. An existing installation still needs an update check.

1. Use the user's normal Codex home. Check for Git, Python 3.10+ and the Codex CLI. Use `python3` where appropriate. Preserve open work and let the user save and quit any running editor before updating.
2. Get the current `install.py` from the official repository's `main` branch in a fresh temporary folder. The direct source is https://raw.githubusercontent.com/ae-seol/pyfigedit/main/install.py. Review the installer and the matching `install_skill.py` and `install_plugin.py`. Only the standalone installer needs to be in the temporary folder. Always check the current branch, even when the displayed release number is unchanged.
3. In that folder, run `python install.py --codex`. The installer locates the registered checkout using the skill receipt or creates a dedicated checkout. Let it manage the virtual environment, skill and plugin registration. Avoid a second permanent clone or a separate marketplace install.
4. Run `python install.py --codex --check` in the same folder. Report the installed version, path and whether the installation was new, updated or already current. Start a new Codex chat to use the tools. Restart Codex if they are missing.

If local edits or an unfamiliar checkout block an update, preserve them and report the exact reason. Never reset, delete or overwrite user work to resolve an installation conflict. Keep the installed checkout in place. Only the temporary download is disposable.
