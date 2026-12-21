# Compose a paper figure

Open the [sample project](../examples/page/figure-1.pyfig.zip) or use the command below. The two source tabs contain synthetic final results. The page is a separate editable tab. Review the sources, then choose **Run linked figures** before exporting.

```sh
python launch.py examples/page/figure-1.pyfig.zip
```

[PDF](../examples/page/figure-1.pdf) · [SVG](../examples/page/figure-1.svg) · [PNG](../examples/page/figure-1.png) · [Combined function and SQLite](../examples/page/figure-1_results.zip)

## Compare open figures

Tabs fit the available width without a horizontal scrollbar. Open **All tabs** to select a tab by its full name when space is limited.

Drag a tab to the left, right, top or bottom of a canvas to split it. A blue highlight shows the drop area. Drag the divider to resize both views or double-click to reset it. Use **Arrange views** beside **+** to tile all tabs or return to a single view. Dropping in the middle of a page places a linked panel. Drop a tab in the middle of an ordinary view to show it there or swap two visible views.

Drag a tab to **New window** on the toolbar, or right-click and select **Open in new window**. Allow pop-ups for this editor if the browser prompts. Detached windows use the main editor's session. Click a canvas to target its layers, properties, source, data, history and export. The detached window also has local tools and a properties panel. Closing a view keeps the tab and its changes. Closing the main editor closes its detached windows. Window placement is local to the current session.

## Build a page

1. Open a Python script and its inputs, a saved project, or an exported function ZIP. Review the source and press Run. Open a second plot in another tab.
2. Press **+** for a blank page. Choose a source thumbnail, drag a tab onto the canvas, or use **Add panel → Import**. A newly placed figure has a separate letter label. Change it by double-clicking. Add another figure and use **Arrange** to fit the page, form a row or column, or make a grid.
3. Double-click a panel to edit the original tab. A visible page refreshes after an edit is committed. Source code changes appear after a successful Run. Placing an existing page copies its current placements as a group, preserving links to its independent sources. Ungroup for individual moves.
4. Choose **History** next to Style to restore an edit. **Save** creates one dated project with all open tabs, staged inputs, captions and up to 100 presentation steps per tab. Right-click an active tab and choose **Save this tab** to include only that tab and the sources it references. Each save creates another copy. History shows up to eight recent previews per tab, including the current view. Each preview is a JPEG at most 240 × 144 pixels. Restoring a step applies the saved layout to the current data.

## Select, group and align

Select with a click. Shift-click adds or removes one item. Drag from blank space or use Ctrl/Cmd-drag to start inside a panel. The selection menu beside the pointer can isolate text, panel tags or panels. Drag inside a multi-selection to move the selection. Ctrl/Cmd+G groups objects. Ctrl/Cmd+Shift+G ungroups them. Double-click to enter a group.

| Shortcut | Distance |
|---|---|
| Ctrl/Cmd + arrow | 0.01 mm |
| Arrow | 0.1 mm |
| Shift + arrow | 1 mm |

With the Layers list focused, selected movable items respond to arrows. Use Alt+arrows for tree navigation. Position locks and fixed data positions are respected. Holding an arrow creates a single undo step for that key press.

Open Align & distribute with Ctrl/Cmd+Shift+A. Choose a reference and hover over an icon. Turn off Keep groups together for individual alignment. Equal gaps require three or more objects. The interaction follows [Inkscape alignment choices](https://inkscape-manuals.readthedocs.io/en/latest/align-and-distribute.html).

## Preview a journal page

Click **Preflight** beside the grayscale icon. Use the right panel to change journal, width, placement, number and caption. Double-click or use Ctrl/Cmd-wheel to zoom. **Fit width**, **Fit page** and **100%** are also available. The sample text and typography simulate a printed page in the browser. This is a layout estimate, separate from the final artwork. It does not compile publisher LaTeX or certify compliance.

| Profile | One column | Two columns |
|---|---:|---:|
| [PRL / APS](https://cdn.journals.aps.org/files/styleguide-pr.pdf) | 86 mm | 178 mm |
| [Nature](https://research-figure-guide.nature.com/figures/building-and-exporting-figure-panels/) | 89 mm | 183 mm |
| [Nature Communications](https://www.nature.com/ncomms/submit/how-to-submit) | 88 mm | 180 mm |

![Preflight with an editable caption](images/pyfigedit-typeset.png)

## Export

Choose **Figure** to save PDF, SVG, PNG, TIFF or EPS. With **Crop to content** enabled, the editor measures the same bounding box used for export, with 0.1 inch padding on each side. The dialog displays physical dimensions and, for raster formats, pixel dimensions. Grayscale preview and the sample article stay out of the exported file.

Choose **Function + DB** for one ZIP with `figure.py` and `results.sqlite`. Placed figures use separate table namespaces, so panel or series names from different tabs can coincide. Run the returned callable in a Python environment with PyFigEdit available. The renderer returns a native Figure before saving. Save the project to keep its full tab structure, history and original sources.
