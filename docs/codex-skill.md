# Local Codex installation

## Install with Codex

Send this line in a Codex chat for both installation and updates.

~~~text
Install https://github.com/ae-seol/pyfigedit
~~~

You need Git, Python 3.10 or later and the Codex CLI. [AGENTS.md](../AGENTS.md) gives Codex the installation steps. To do the same thing manually, save the current [install.py](https://raw.githubusercontent.com/ae-seol/pyfigedit/main/install.py) in a temporary folder, review it and run `python install.py --codex` there. Use `python3` if needed.

The first install creates a checkout under the Codex home in `tools/pyfigedit`. Running the installer from an existing official main checkout uses that folder for a first install. The checkout owns `.venv` and the generated marketplace in `.pyfigedit/marketplace`. The user skill lives under `$CODEX_HOME/skills/pyfigedit` or `~/.codex/skills/pyfigedit`. Its location pointer keeps the launcher independent of the caller's working directory. Keep the checkout where it was installed.

The installer uses the [Codex plugin format](https://developers.openai.com/plugins/build/plugins) and the [local marketplace layout](https://github.com/openai/plugins/blob/main/.agents/plugins/marketplace.json). The local plugin provides three tools.

- `open_figure` launches the editor and returns a private URL. Projects always open for review. Python files open for review by default. Pass the link of an open editor as `window` to add the plot there as a new tab, for example after "Add the 3D surface to the same window".
- `convert_figure` runs a reviewed plot with its final inputs and returns `figure.py` and `results.sqlite` after an independent replay. No editor opens. Set `require_3d=true` to reject a flat projection.
- `pyfigedit_status` reports the local editor and Python versions.

For a notebook, ask for the plot by title or output filename. Codex can inspect cell sources without running the notebook, then pass only reviewed Python cells as `cells=[3, 6]`. Cell numbers start at 1 and include Markdown. For scripts that create several figures, `figure_index=2` selects the second populated figure in creation order. This selects the result after running the supplied code. See [targeted conversion](../skills/pyfigedit/references/authoring.md#targeted-conversion) for examples.

## Updates

Save your work, choose **File → Quit editor**, then send `Install https://github.com/ae-seol/pyfigedit` in Codex again. Codex gets the [current installer](https://raw.githubusercontent.com/ae-seol/pyfigedit/main/install.py) from the official `main` branch. The installer finds the existing checkout through the skill's installation record, even if you chose a different folder name.

The installer compares Git commits, so it picks up changes even when the release number stays the same. It updates the editor, skill and plugin in place and checks all three. If the checkout is current and the checks pass, it skips reinstallation. Opening the editor does not fetch updates.

Your projects, fonts, settings and virtual environment stay in place. For a registered source ZIP, the installer checks the original files against their Git tag before attaching repository history. Local source or skill edits stop the update so you can review them.

### Local checks

Inside an existing checkout, use `--check` to verify the installation without fetching updates. Use `--local` only when you want to install the files in that checkout as they are.

~~~sh
python install.py --codex --check
python install.py --codex --local
~~~

## Example conversation

> Draw two panels from these summary arrays. Keep the mean, uncertainty bounds and residuals in a SQLite file. Give the panels stable names.

> Open the editor for this figure and give me the link.

> Keep the styles, replace the results database, and verify the units before applying the old limits.

The [skill](../skills/pyfigedit/SKILL.md) gives Codex the conversion contract. A reference to “this figure” uses the relevant files in the conversation. A separate chat may need a project path. Automatic tool selection depends on the client and context. Mention `$pyfigedit` explicitly if needed.

## Check or recover

```sh
python install.py --codex --check
codex plugin list --marketplace pyfigedit-local --json
python launch.py link --demo panels
```

A new chat should pick up the installed skill and tools. Restart Codex if necessary. Without a compatible CLI, `python install.py --skill` and `python launch.py link figure.py --trusted` still work. Add `--no-browser` to get the local address without opening a window. File → Quit editor closes the process.

Existing skill edits are protected by a local file receipt. Back up a locally modified skill before replacing it. Remove the plugin with `codex plugin remove pyfigedit@pyfigedit-local`. Keep local font files and personal defaults in `~/.pyfigedit` separate from the checkout.

## Multi-panel requests

> Make one 178 mm page from these two analysis results. Keep the individual panels editable. Then open it and send me the link.

For previously prepared sources Codex can run `python launch.py assemble first/ second/ --out article.pyfig.zip --width 178 --columns 2 --reviewed` after reviewing both renderers. The plugin can then open `article.pyfig.zip`. Double-click a placed panel to revisit its own source. The full workflow is in [Paper figures](publication.md).
