# Local Codex installation

## Install with Codex

> Install https://github.com/ae-seol/pyfigedit in its own folder with the local Codex plugin and skill. Run python install.py --codex and python install.py --codex --check.

The repository instructions point Codex to `python install.py --codex`. The checkout owns `.venv` and the generated marketplace in `.pyfigedit/marketplace`. The user skill lives under `$CODEX_HOME/skills/pyfigedit` or `~/.codex/skills/pyfigedit`. Its location pointer keeps the launcher independent of the caller's working directory. Keep the checkout where it was installed.

The installer uses the [Codex plugin format](https://developers.openai.com/plugins/build/plugins) and the [local marketplace layout](https://github.com/openai/plugins/blob/main/.agents/plugins/marketplace.json). It registers a local stdio process with two tools, `pyfigedit_status` and `open_figure`. The second tool launches a separate loopback editor, checks its bootstrap response and returns a private URL. Project files always open in review mode. A Python file opens in review mode by default.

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

Rerun the installer after a Git update. Existing skill edits are protected by a local file receipt. Back up a locally modified skill before replacing it. Remove the plugin with `codex plugin remove pyfigedit@pyfigedit-local`. Keep local font files and personal defaults in `~/.pyfigedit` separate from the checkout.

## Multi-panel requests

> Make one 178 mm page from these two analysis results. Keep the individual panels editable. Then open it and send me the link.

For previously prepared sources Codex can run `python launch.py assemble first/ second/ --out article.pyfig.zip --width 178 --columns 2 --reviewed` after reviewing both renderers. The plugin can then open `article.pyfig.zip`. Double-click a placed panel to revisit its own source. The full workflow is in [Paper figures](publication.md).
