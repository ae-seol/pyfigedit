---
name: pyfigedit
description: Turn Python plots, selected Jupyter cells or final data into editable scientific figures. Use for Matplotlib and PyFigEdit, requests to adjust individual curves, labels, legends, panels or 3D views, convert an AI-generated plot with its code and data, assemble a paper figure, or “edit 창 열어줘” after plotting.
---

# PyFigEdit

Prefer the local plugin. Use `convert_figure` for files only and `open_figure` for interactive editing. CLI examples use paths relative to this skill directory. In a research directory use the absolute script path. For a project-specific environment use its editor package or set `PYFIGEDIT_ROOT` to the checkout.

## Convert once

Identify the requested output and its final inputs in one pass. Keep originals intact and work locally. Use the first matching route, even at high reasoning effort. Skip updates and unrelated repository exploration. Review code before running it. Do not start training, simulations, downloads or database writes for a conversion.

1. **Already editable** — reuse an active link, saved project, results ZIP or existing `figure.py` and `results.sqlite`. Only open it if requested.
2. **Open for editing** — when the user only wants the editor and a trusted plotting function already reads final values, open that function and its inputs directly with `open_figure` below. Pass `entry` if needed. This skips an extra conversion and replay. Keep native 3D axes. For an explicit depth check, portable conversion or data extraction use the next route.
3. **Live Matplotlib figure** — run `pyfigedit.freeze(fig, out="paper-edit")` once in the existing interpreter. Use a new output folder.
4. **Files only** — call `convert_figure` once with the reviewed Python `source`, final `files` and `trusted=true`. Use absolute paths. Without that tool run `python scripts/pyfig.py freeze plot.py --data summary.npz --out paper-edit` once.
5. **Portable files and a live editor together** — use that freeze command with `--open --no-browser`, leave the process running and return its private link and paths. This reuses the verified figure.

On `verified=true` or a successful freeze, return the two paths and any relevant warning, then stop. Replay and data checks are built in. Skip screenshots, extra renders, exports and visual comparisons unless requested or resolving a specific error.

## Target the requested plot

- **Notebook** — prefer a live Figure. For an `.ipynb` file, `python scripts/pyfig.py cells paper.ipynb` lists cells without running them. Append `--show 3 6` to read just those sources. Pass reviewed setup, final data and drawing cells in notebook order as `cells=[3,6]` or `--cells 3 6`. Count every cell from 1, including Markdown. Never run the entire notebook by default.
- **Several outputs** — match the requested title, saved filename or panel to the drawing calls. Set `figure_index=2` or `--figure-index 2` for the second populated Figure in creation order. Panels in one Figure stay together. The index selects an output after execution, so exclude expensive or unsafe code first. Use freeze for these options if the tool lacks them.
- **Project inputs** — use `entry` for a specific builder and `arguments` for named inputs. For nested paths or duplicate filenames, preserve the directory tree and set `cwd` to its trusted working directory. See [input examples](references/authoring.md#targeted-conversion) only if needed.
- **Expensive analysis** — if a matching result table, mesh or array is already saved, reuse it with just the drawing calls. Keep the exact coordinates, cell edges, masks and units. Never rerun a parameter sweep just to redraw its result.
- **Image or other renderer** — if the user wants individual objects, look for the matching plotting code or final arrays nearby. Use a small [drawing adapter](references/authoring.md#manual-adapter) when necessary. Preserve measured values and name any missing input. Pixels alone open as a single layer.

**Depth when needed** — keep XYZ, vector components and cameras. When 3D is requested or the source has native 3D plots, pass `require_3d=true` to the tool, `--require-3d` to the CLI, or `require_3d=["panel_id"]` in Python. Only if a panel is flattened, trace its immediate drawing helper to the arrays before projection. Identify missing inputs. Never invent depth from pixels.

For large figures, open the original once and let the user edit directly on the full canvas. Split only on request. Use **Split by axes → One tab per row** for grids or **One tab per axis** for individual panels. Check the grouping preview for irregular layouts. **Merge** brings supported edits back to the original.

## Draw a new figure

Separate processing from drawing. Keep final results, units and stable panel and series IDs. Assign a panel gid and a dotted series gid. For a new trace adapt the [XY example](assets/plot.py).

## Assemble a page

Use `python scripts/pyfig.py assemble A B --reviewed --out paper.pyfig.zip --width 178 --columns 2` with two prepared source folders or individual project files. Only use `--reviewed` when their Python is trusted and may run. Preserve existing projects and choose a new output name. For in-memory figures use `pyfigedit.assemble({"Trace": fig1, "Map": fig2}, out="paper.pyfig.zip")`. The page and its source tabs travel together. Use the requested publication width. See [delivery options](references/delivery.md) for headless PDF, image and function exports.

## Open the editor

1. Use the most recent relevant saved project, prepared renderer and inputs, or image. Reuse a working local link when it still targets the right figure. If two plots are requested on one page, assemble them first. Do not substitute a demo for a user's plot.
2. Call the local plugin's `open_figure` with absolute `source` and `files` paths. A sibling `results.sqlite` is detected for `figure.py`. Set `trusted=true` for a verified renderer you just produced. Existing projects and results ZIPs open for review. To add another plot to an editor that is still open, pass its complete private link as `window`. The plot arrives there as a new tab and the link stays the same. Without the plugin, `python scripts/pyfig.py link /path/to/figure.py --trusted` launches the verified renderer and returns JSON.
3. Provide the **complete private URL** including its fragment in a clickable Markdown link to the user. Do not write it into files, commits or shared reports. A tabbed project shows saved previews. Use Run linked figures only after reviewing the source tabs. Double-click a placed panel to open its source.
4. Keep guidance short. Ctrl+S pins a checkpoint and preview. Save downloads the project with its inputs and history. In a reopened project, History shows previews before Run. Use Restore after reviewing and running the code. Export offers artwork, Function + DB, or Notebook + DB. For Jupyter, extract the notebook ZIP and keep `figure.ipynb` beside `results.sqlite`. File → Quit editor stops the server. For a file-only request leave the browser closed.

## Updates

Only when the user requests installation or an update, follow the [current installation steps](https://github.com/ae-seol/pyfigedit/blob/main/AGENTS.md). Review the [latest installer](https://raw.githubusercontent.com/ae-seol/pyfigedit/main/install.py) in a fresh temporary folder. Run `python install.py --codex` there, then `python install.py --codex --check`. Let the installer compare commits and reuse the registered checkout even if the version number is unchanged. Preserve local edits. Do not update while drawing or opening a figure.
