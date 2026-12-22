# Install or update PyFigEdit in Codex

When the user asks `Install https://github.com/ae-seol/pyfigedit`, install the editor, the local Codex plugin and the skill. If PyFigEdit is already installed, use the same procedure to update it. An existing installation still needs an update check.

1. Use the user's normal Codex home. Check for Git, Python 3.10+ and the Codex CLI. Use `python3` where appropriate. Preserve open work and let the user save and quit any running editor before updating.
2. Get the current `install.py` from the official repository's `main` branch in a fresh temporary folder. The direct source is https://raw.githubusercontent.com/ae-seol/pyfigedit/main/install.py. Review the installer and the matching `install_skill.py` and `install_plugin.py`. Only the standalone installer needs to be in the temporary folder. Always check the current branch, even when the displayed release number is unchanged.
3. In that folder, run `python install.py --codex`. The installer locates the registered checkout using the skill receipt or creates a dedicated checkout. Let it manage the virtual environment, skill and plugin registration. Avoid a second permanent clone or a separate marketplace install.
4. Run `python install.py --codex --check` in the same folder. Report the installed version, path and whether the installation was new, updated or already current. Start a new Codex chat to use the tools. Restart Codex if they are missing.

If local edits or an unfamiliar checkout block an update, preserve them and report the exact reason. Never reset, delete or overwrite user work to resolve an installation conflict. Keep the installed checkout in place. Only the temporary download is disposable.

If the user explicitly requests the Python editor alone, follow the editor-only instructions in README.md. Keep private editor links out of files and logs.
