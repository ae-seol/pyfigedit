---
name: pyfigedit
description: Draw scientific plots and paper figures from summary data, convert existing plotting code, assemble several panels and open the local PyFigEdit editor. Use for Matplotlib figures, PyFigEdit projects, requests to convert a figure, or “open the editor” and “edit 창 열어줘” after plotting.
---

# PyFigEdit

Prefer the local plugin. Use `convert_figure` for files only and `open_figure` for interactive editing. CLI examples use paths relative to this skill directory. In a research directory use the absolute script path. For a project-specific environment use its editor package or set `PYFIGEDIT_ROOT` to the checkout.

## Convert once

Use the requested figure, its plotting source and final data. Keep files local and preserve the originals. For routine requests take the first matching route and stop, even at high reasoning effort. Skip version checks, updates and repository exploration. If review is needed, read the plot and identify its final inputs in one pass.

1. **Already editable** — reuse an active link, a saved project, a results ZIP or an existing `figure.py` and `results.sqlite`. Open it directly. A standalone image opens as one layer.
2. **Open for editing** — when the user only wants the editor and a trusted plotting function already reads final values, open that function and its inputs directly with `open_figure` below. Pass `entry` if needed. This skips an extra conversion and replay. Keep native 3D axes. For an explicit depth check, portable conversion or data extraction use the next route.
3. **Live Matplotlib figure** — run `pyfigedit.freeze(fig, out="paper-edit")` once in the existing interpreter. Use a new output folder.
4. **Files only** — call `convert_figure` once with the reviewed Python `source`, final `files` and `trusted=true`. Use absolute paths. Omit `entry` and `out` unless needed. On `verified=true` return the two paths and any relevant warning, then stop. Without that tool run `python scripts/pyfig.py freeze plot.py --entry plot --data summary.npz --out paper-edit` once.
5. **Portable files and a live editor together** — use that freeze command with `--open --no-browser`, leave the process running and return its private link and paths. This reuses the verified figure. Never execute unreviewed Python.

**Depth when needed** — keep XYZ, vector components and cameras. When 3D is requested or the source has native 3D plots, pass `require_3d=true` to the tool, `--require-3d` to the CLI, or `require_3d=["panel_id"]` in Python. Only if a panel is flattened, trace its immediate drawing helper to the arrays before projection. Identify missing inputs. Never invent depth from pixels.

The converter already replays the function and checks data integrity. On success, return the paths or open the editor as requested and stop. Skip extra screenshots, repeated renders, test exports, visual comparisons and alternate databases unless requested or needed to resolve a specific error. Consult the [conversion guide](references/authoring.md) only for a failed conversion, a custom adapter or an explicit audit.

For large figures, open the original once and let the user edit directly on the full canvas. Split only on request. Use **Split by axes → One tab per row** for grids or **One tab per axis** for individual panels. Check the grouping preview for irregular layouts. **Merge** brings supported edits back to the original.

## Draw a new figure

Separate processing from drawing. Keep final results, units and stable panel and series IDs. Assign a panel gid and a dotted series gid. For a new trace adapt the [XY example](assets/plot.py).

## Assemble a page

Use `python scripts/pyfig.py assemble A B --reviewed --out paper.pyfig.zip --width 178 --columns 2` with two prepared source folders or individual project files. Only use `--reviewed` when their Python is trusted and may run. Preserve existing projects and choose a new output name. For in-memory figures use `pyfigedit.assemble({"Trace": fig1, "Map": fig2}, out="paper.pyfig.zip")`. The page and its source tabs travel together. Use the requested publication width. See [delivery options](references/delivery.md) for headless PDF, image and function exports.

## Open the editor

1. Use the most recent relevant saved project, prepared renderer and inputs, or image. Reuse a working local link when it still targets the right figure. If two plots are requested on one page, assemble them first. Do not substitute a demo for a user's plot.
2. Call the local plugin's `open_figure` with absolute `source` and `files` paths. A sibling `results.sqlite` is detected for `figure.py`. Set `trusted=true` for a verified renderer you just produced. Existing projects and results ZIPs open for review. Without the plugin, `python scripts/pyfig.py link /path/to/figure.py --trusted` launches the verified renderer and returns JSON.
3. Provide the **complete private URL** including its fragment in a clickable Markdown link to the user. Do not write it into files, commits or shared reports. A tabbed project shows saved previews. Use Run linked figures only after reviewing the source tabs. Double-click a placed panel to open its source.
4. Keep guidance short. Save writes a project with tabs, inputs and history. Export offers artwork or Function + DB. File → Quit editor stops the server. For a file-only request leave the browser closed.

## Updates

Only when the user requests installation or an update, follow the [current installation steps](https://github.com/ae-seol/pyfigedit/blob/main/AGENTS.md). Review the [latest installer](https://raw.githubusercontent.com/ae-seol/pyfigedit/main/install.py) in a fresh temporary folder. Run `python install.py --codex` there, then `python install.py --codex --check`. Let the installer compare commits and reuse the registered checkout even if the version number is unchanged. Preserve local edits. Do not update while drawing or opening a figure.
