---
name: pyfigedit
description: Draw scientific plots and paper figures from summary data, convert existing plotting code, assemble several panels and open the local PyFigEdit editor. Use for Matplotlib figures, PyFigEdit projects, requests to convert a figure, or “open the editor” and “edit 창 열어줘” after plotting.
---

# PyFigEdit

Use `python scripts/pyfig.py` relative to this skill directory. Use the absolute script path when working in a research directory. `check` reports the installation. For a project-specific analysis environment use the editor package from that environment or set `PYFIGEDIT_ROOT` to the checkout.

## Draw or convert

- Before converting, check whether the supplied file is a wrapper, a generated drawing, a saved projection, or an embedded image. Trace the immediate drawing call and input shapes. For 3D, keep the XYZ arrays, vector components and camera before projection. Use `freeze(..., require_3d=True)` or pass the expected 3D panel IDs. Check that each converted panel rotates and replays with its original data.
- For suspected flattened 3D panels, follow the supplied local drawing helpers by default. When unambiguous pre-projection arrays and camera settings are available, convert directly from that stage and check the named panels. Keep ordinary 2D figures on the normal path. Avoid repeating analysis, running unreviewed code or searching unrelated files. If the source is incomplete, identify the flat panels and missing inputs and offer a deeper conversion. Never infer missing depth from the artwork. Preserve the user's originals.

- Look for an existing result, Figure or project first. Use the target figure in the current conversation. Preserve the user's original analysis and manual presentation changes. Keep work local unless asked to share it.
- When drawing a scientific figure, separate preprocessing from plotting. Keep final results, units and stable panel and series IDs. Assign a panel gid and a dotted series gid. For a simple new trace adapt [the XY example](assets/plot.py).
- For a requested conversion, deliver `figure.py` with one public `make_figure(database)` and `results.sqlite`. Follow [the conversion guide](references/authoring.md). Use `python scripts/pyfig.py freeze plot.py --entry plot --data summary.npz --out paper-edit` against trusted inputs. Omit unused flags. The output folder must be new. Prefer `pyfigedit.freeze(fig, out="paper-edit")` if the Figure already exists or repeating the analysis would be costly.
- Check panel names, coordinates, masks, uncertainty, units, limits and legends against the source. Check the final appearance. If capture cannot handle an object, use the manual adapter in the guide and name any differences. A bitmap alone can open as one layer. It cannot supply exact measured data.

## Assemble a page

Use `python scripts/pyfig.py assemble A B --reviewed --out paper.pyfig.zip --width 178 --columns 2` with two prepared source folders or individual project files. Only use `--reviewed` when their Python is trusted and may run. Preserve existing projects and choose a new output name. For in-memory figures use `pyfigedit.assemble({"Trace": fig1, "Map": fig2}, out="paper.pyfig.zip")`. The page and its source tabs travel together. Use the requested publication width. See [delivery options](references/delivery.md) for headless PDF, image and function exports.

## Open the editor

1. Use the most recent relevant saved project, prepared renderer and inputs, or image. Reuse a working local link when it still targets the right figure. If two plots are requested on one page, assemble them first. Do not substitute a demo for a user's plot.
2. Call the local plugin's `open_figure` with absolute `source` and `files` paths. A sibling `results.sqlite` is detected for `figure.py`. Set `trusted=true` for a verified renderer you just produced. Existing projects and results ZIPs open for review. Without the plugin, `python scripts/pyfig.py link /path/to/figure.py --trusted` launches the verified renderer and returns JSON.
3. Provide the **complete private URL** including its fragment in a clickable Markdown link to the user. Do not write it into files, commits or shared reports. A tabbed project shows saved previews. Use Run linked figures only after reviewing the source tabs. Double-click a placed panel to open its source.
4. Keep guidance short. Save writes a project with tabs, inputs and history. Export offers artwork or Function + DB. File → Quit editor stops the server. For a file-only request leave the browser closed.

## Updates

Only when the user requests installation or an update, follow the [current installation steps](https://github.com/ae-seol/pyfigedit/blob/main/AGENTS.md). Review the [latest installer](https://raw.githubusercontent.com/ae-seol/pyfigedit/main/install.py) in a fresh temporary folder. Run `python install.py --codex` there, then `python install.py --codex --check`. Let the installer compare commits and reuse the registered checkout even if the version number is unchanged. Preserve local edits. Do not update while drawing or opening a figure.
