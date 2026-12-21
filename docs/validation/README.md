# Checks for the packaged editor

The working checkout tests the 24 built-in examples, including the copyable function, data export, numerical integrity and PDF output. Automated browser checks cover 2D and 3D ranges, style and marker menus, colormaps, 3D rotation, linked panels, split and detached views, and reopening saved projects.

The wheel is installed into a separate Python environment. The release tests compare the installed package with the source archive, fetch local assets and open the examples through the editor. A failed candidate leaves the previous verified version selected.

The five **Code transfer → Research papers** examples include the authors' scripts, selected inputs and attribution. We check the scripts against the reviewed copies and compare the plotted values before and after editing. The [example credits and terms](../../pyfigedit/DATA-NOTICES.md) describe sources and changes. Other research inputs and the separate validation study stay outside the distribution.

[Local test instructions](../testing.md) · [Data model and workflow](../workflow.md)

## Operating systems

On Windows and Ubuntu 22.04 under WSL 2 we test the same Python wheel. Each gets its own Python environment, local server and Chromium browser. The transfer test saves two projects on Windows, reopens and changes them on Linux, then opens the revised files on Windows. It compares the numerical data, line appearance, camera angles and axis limits, and exports PNG, PDF and a Python function with SQLite at each step.

For macOS we check binary package availability for CPython 3.11 on Apple Silicon and Intel. When configured, a rootless Darling compatibility run also starts the server with Intel Mac Python, edits two SQLite panels and exports PNG and PDF. We expect the Python web editor to work on macOS. Operation on physical Macs, native window behavior and Safari have not been verified. The local release report records the checks that ran for each build.
