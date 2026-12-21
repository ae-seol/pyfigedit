# Delivery

Run `python scripts/pyfig.py deliver --help` for supported options. The destination must be new. This command renders without a GUI. Review embedded Python before using `--reviewed` on a project. For edit-only work prefer `open`. Use `freeze` first when the analysis should be isolated from plotting.

```sh
python scripts/pyfig.py deliver paper-edit/figure.py --data paper-edit/results.sqlite --preset prl --column single --keep-colors --out paper-render --verify
python scripts/pyfig.py deliver revised.pyfig.zip --reviewed --replace-data results.sqlite next.sqlite --out paper-next --verify
```

- `--data-as results.sqlite path/to/alternate.sqlite` stages another database under the expected name. `--replace-data` changes a project input. Preserve panel and series keys, units and the meaning of each field.
- `--preset` accepts nature-communications, nature, prl, ieee, clean or presentation. Use the requested widths and colors. Presets are starting points. Review current journal rules separately when compliance is requested.
- `--layout` reuses saved settings with the original renderer. `--panel` selects an axes ID or gid. `--xlim` and `--ylim` are display limits. `--fit-y` follows the visible X window.
- By default the project references each staged input by name. `--include-data` includes **all** staged inputs. `--bundle` produces a replayable Python archive with files. Use these only with inputs allowed for delivery. For restricted sources and arguments use `--layout-only`.
- `--verify` repeats the render and checks pixels. Use on the frozen pair or a deterministic, repeatable source. It verifies replay, not scientific correctness. Check final PDF labels, units, clipping and alignment.
- Return the requested exports and explain how to reopen them locally. For interactive work, use File → Save project to retain layout and optional history. Edited function is the reusable copy. Standalone .py includes the necessary rendering helpers.

## Pages

```sh
python scripts/pyfig.py assemble trace-fit/ heatmap/ --out paper.pyfig.zip --width 178 --columns 2 --reviewed
python scripts/pyfig.py deliver paper.pyfig.zip --reviewed --formats pdf png --out paper-print
```

The first command accepts prepared renderer directories, results ZIPs or single-figure projects with complete inputs. It writes one linked project in a new file. Its tabs can use the same file and series names. The second renders the active tab and its linked sources, leaving unrelated tabs unexecuted. For an authorized delivery of the source and final inputs, add `--include-data --bundle`. Verification of a composed renderer needs support for converting all its artists. Use `--verify` on supported deterministic inputs. File → Save keeps the editable history. Export → Function + DB captures the final result in a separate ZIP.
