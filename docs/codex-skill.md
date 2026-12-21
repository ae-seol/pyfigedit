# Local Codex installation

## Install with Codex

Send this line in a Codex chat for both installation and updates.

~~~text
Install https://github.com/ae-seol/pyfigedit
~~~

You need Git, Python 3.10 or later and the Codex CLI. [AGENTS.md](../AGENTS.md) gives Codex the installation steps. To do the same thing manually, save the current [install.py](https://raw.githubusercontent.com/ae-seol/pyfigedit/main/install.py) in a temporary folder, review it and run `python install.py --codex` there. Use `python3` if needed.

The first install creates a checkout under the Codex home in `tools/pyfigedit`. Running the installer from an existing official main checkout uses that folder for a first install. The checkout owns `.venv` and the generated marketplace in `.pyfigedit/marketplace`. The user skill lives under `$CODEX_HOME/skills/pyfigedit` or `~/.codex/skills/pyfigedit`. Its location pointer keeps the launcher independent of the caller's working directory. Keep the checkout where it was installed.

The installer uses the [Codex plugin format](https://developers.openai.com/plugins/build/plugins) and the [local marketplace layout](https://github.com/openai/plugins/blob/main/.agents/plugins/marketplace.json). It registers a local stdio process with two tools, `pyfigedit_status` and `open_figure`. The second tool launches a separate loopback editor, checks its bootstrap response and returns a private URL. Project files always open in review mode. A Python file opens in review mode by default.

## Updates

Save your work and use **File → Quit editor**. Send the same request above. The installer uses the Codex skill receipt to locate the registered installation even if you chose a different folder name. Version 0.4.0 already wrote this receipt. Use the latest installer for the first upgrade from 0.4.0.

The installer checks the official main branch and fast-forwards a clean checkout. It keeps your virtual environment, personal projects, fonts and settings. For a registered source ZIP it compares the original files with the corresponding Git tag before attaching the repository history. If a tracked file or installed skill has local edits, it stops. Keep your edits separately and review the changes before retrying.

The installer then checks Python dependencies, the skill and the plugin registration. When the installed commit is current and checks pass, it skips reinstallation. Opening the editor does not fetch updates. Use the following commands inside an existing checkout for a local installation pinned to those files or for a check without fetching.

~~~sh
python install.py --codex --local
python install.py --codex --check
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
