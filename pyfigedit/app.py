"""Public entry point. CLI and notebooks share the same local server."""

from __future__ import annotations

import atexit
import copy
import inspect
import json
import os
import sys
import threading
import tokenize
import webbrowser
from pathlib import Path

from .server import Server
from .source import callable_source
from .studio import Studio
from .workspace import (
    MAX_BYTES,
    MAX_TEXT,
    Workspace,
    demo,
    layout_only,
    project,
    read_layout,
)


class Editor:
    """Handle for a running local editor; the final project survives close()."""

    def __init__(self, studio, port=0):
        self._input_figure = None
        self.server = Server(studio, port)
        self.url = self.server.url
        self._thread = threading.Thread(target=self._serve, name="pyfigedit-server", daemon=True)
        self._thread.start()
        atexit.register(self.close)

    def _serve(self):
        try:
            self.server.serve_forever(poll_interval=0.1)
        finally:
            self.server.server_close()
            self.server.documents.close()
            atexit.unregister(self.close)

    def __repr__(self):
        status = "closed" if self.closed else self.url
        return f"PyFigEdit({status})"

    @property
    def closed(self):
        return not self._thread.is_alive()

    @property
    def studio(self):
        return self.server.documents.primary

    @property
    def project(self):
        """Last successfully rendered project. Uncompiled text drafts are excluded."""
        return copy.deepcopy(self.studio.info)

    @property
    def edits(self):
        return self.project["edits"]

    @property
    def layout(self):
        """Reusable JSON settings, without plotting code, paths or input data."""
        return layout_only(self.project)

    def apply_to(self, fig):
        """Apply the committed layout to another newly built Figure."""
        from . import apply_layout

        return apply_layout(fig, self.project)

    def get_figure(self):
        """Return an independent edited copy of a supplied notebook Figure, even after close."""
        if self._input_figure is None:
            raise ValueError(
                "Use get_figure() with edit(fig). For a function use apply_to(fresh_figure)."
            )
        import pickle

        return self.apply_to(pickle.loads(self._input_figure)["original_figure"])

    def export_notebook(self):
        """Return the primary tab's last successful plot as a notebook and SQLite ZIP."""
        from .notebook_export import export_notebook

        studio = self.studio
        with studio._lock:
            if not studio.active or studio.closed:
                raise ValueError("Run the figure and keep the editor open before exporting.")
            token = studio.active.token
        return export_notebook(studio, token)

    def get_code(self, mode="edited"):
        """Get edited module, one def, compact code, layout helper, or source."""
        if mode == "source":
            return self.project["source"]
        if mode not in (
            "paste",
            "edited",
            "function",
            "runnable",
            "compact",
            "compact_function",
            "layout",
        ):
            raise ValueError(
                "mode must be 'source', 'paste', 'edited', 'function', 'runnable', 'compact', 'compact_function', or 'layout'"
            )
        current = self.studio.active
        if current is None:
            raise RuntimeError("Run the Figure first.")
        if not self.closed:
            code = self.studio.generate(current.token)
        else:
            from .calls import include_call
            from .codes import versions

            doc = current.document
            code = versions(
                doc, current.result["entry"], doc["edits"], current.result["scene"]["nodes"]
            )
            code = include_call(code, doc, current.result)
        if code[mode] is None:
            raise ValueError("Cannot combine this source into one function. Use mode='edited'.")
        return code[mode]

    def wait(self):
        """Block until the browser's Quit command, close(), or Ctrl+C."""
        try:
            while self._thread.is_alive():
                self._thread.join(timeout=0.3)
        except KeyboardInterrupt:
            self.close()
        return self

    def close(self):
        if self._thread.is_alive():
            self.server.shutdown()
            self._thread.join(timeout=15)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def _notebook():
    return (
        "ipykernel" in sys.modules
        or hasattr(sys, "ps1")
        or bool(getattr(sys.flags, "interactive", 0))
    )


def _source_doc(source, args, ns, entry, cwd):
    filename = "figure.py"
    if callable(source):
        bound = inspect.signature(source).bind_partial(*args)
        for k in bound.arguments:
            if inspect.signature(source).parameters[k].kind == inspect.Parameter.VAR_POSITIONAL:
                raise ValueError("Replace *args with explicit parameters.")
        body, external, path = callable_source(source)
        ns.update({**external, **ns, **bound.arguments})
        entry = entry or source.__name__
        if path and Path(path).exists():
            file = Path(path).resolve()
            cwd = cwd or file.parent
            filename = file.name
        else:
            filename = f"{entry}.py"
    elif args:
        raise TypeError("Positional inputs require a Python function.")
    elif isinstance(source, os.PathLike) or (
        isinstance(source, str)
        and "\n" not in source
        and len(source) < 300
        and source.lower().endswith(".py")
    ):
        path = Path(source).expanduser().resolve(strict=True)
        with tokenize.open(path) as f:
            body = f.read()
        filename = path.name
        cwd = cwd or path.parent
    elif isinstance(source, str):
        body = source
    elif hasattr(source, "savefig") and hasattr(source, "get_size_inches"):
        ns["original_figure"] = source
        entry = "make_figure"
        body = (
            "def make_figure(original_figure):\n"
            "    # Supply the original Matplotlib Figure in your Python session.\n"
            "    return original_figure\n"
        )
    else:
        raise TypeError("Supply a Figure, function, .py path or Python source.")
    return project(
        {
            "source": body,
            "filename": filename,
            "name": Path(filename).stem,
            "entry": entry,
            "cwd": str(cwd or ""),
        }
    )


def edit(
    source=None,
    /,
    *args,
    data=None,
    arguments=None,
    files=None,
    entry="",
    cwd=None,
    port=0,
    layout=None,
    open_browser=True,
    block=None,
    timeout=120,
    example="spectrum",
    auto=True,
    print_url=False,
):
    """Open a local Matplotlib editor and return an Editor handle.

    edit(plot, x, y) passes the original positional arguments through a private
    temporary snapshot. edit("plot.py", files=["run.csv"]) stages file copies.
    edit("plot.pyfig.zip") opens a saved project for review before execution.
    edit("measurements.csv") opens the plotting dialog for a data file.
    data is a {variable: Python object} mapping. arguments is the JSON-compatible
    run configuration and can refer to staged variables via "$name".
    layout accepts an editor.layout dictionary or a saved .pyfig-layout.json.
    Code executes in a worker with the caller's local permissions.
    """
    studio, original = _prepare_studio(
        source, *args, data=data, arguments=arguments, files=files, entry=entry, cwd=cwd,
        layout=layout, timeout=timeout, example=example, auto=auto,
    )
    return _serve(studio, port, original, open_browser, block, print_url)


def _prepare_studio(
    source, /, *args, data=None, arguments=None, files=None, entry="", cwd=None,
    layout=None, timeout=120, example="spectrum", auto=True, cells=None,
):
    """Stage inputs identically for conversion and interactive use."""
    ns = dict(data or {})
    if not all(isinstance(k, str) and k.isidentifier() and not k.startswith("__") for k in ns):
        raise ValueError("Use Python identifiers for data keys.")
    metadata = None
    book = None
    view = None
    plot_file = None
    path_input = isinstance(source, (str, os.PathLike)) and "\n" not in str(source)
    if path_input and Path(source).suffix.lower() == ".ipynb":
        from .inputs import notebook_source

        if args:
            raise TypeError("Use named arguments for a notebook.")
        path = Path(source).expanduser().resolve(strict=True)
        doc = project({
            "source": notebook_source(path, cells),
            "filename": path.with_suffix(".py").name,
            "name": path.stem,
            "entry": entry,
            "cwd": str(cwd or path.parent),
        })
        staged = {}
    elif path_input and Path(source).suffix.lower() in (
        ".csv",
        ".tsv",
        ".dat",
        ".txt",
        ".npz",
        ".npy",
        ".sqlite",
        ".sqlite3",
        ".db",
    ):
        if args or ns or entry or cwd or files or arguments or layout:
            raise TypeError(
                "Open one data file to choose columns, or pass a .py source with its files and arguments."
            )
        path = Path(source).expanduser()
        if path.stat().st_size > MAX_BYTES:
            raise ValueError("Data file exceeds 512 MiB.")
        plot_file = path.name
        doc = project({"name": path.stem[:100]})
        staged = {path.name: path.read_bytes()}
        metadata = {path.name: {"mode": "path"}}
        auto = False
    elif path_input and str(source).lower().endswith(
        (".png", ".jpg", ".jpeg", ".tiff", ".tif", ".webp")
    ):
        from .documents import image_input

        image = Path(source).expanduser()
        if image.stat().st_size > MAX_BYTES:
            raise ValueError("Image is too large.")
        doc, staged, metadata = image_input(image.name, image.read_bytes())
    elif (
        isinstance(source, (str, os.PathLike))
        and "\n" not in str(source)
        and str(source).lower().endswith((".pyfig", ".pyfig.json", ".zip"))
    ):
        if args:
            raise TypeError("Use data or arguments with saved projects.")
        path = Path(source).expanduser()
        if path.stat().st_size > MAX_BYTES + MAX_TEXT + 1024**2:
            raise ValueError("Project file too large.")
        from .documents import unpack_book, result_input

        raw = path.read_bytes()
        book = unpack_book(raw, background=True)
        if book:
            doc, staged, metadata, _ = book[1][book[0]]
        else:
            pair = result_input(raw, background=True)
            if pair:
                doc, staged, metadata = pair
            else:
                doc, staged, metadata, view = Workspace.unpack_project(raw, include_preview=True, background=True)
        # A saved project may include Python from another author. Require an
        # explicit Run gesture, including when invoked via Windows drag/drop.
        auto = False
        if cwd is not None:
            doc["cwd"] = str(cwd)
        if entry:
            doc["entry"] = entry
    elif source is None:
        if args:
            raise TypeError("Supply a function for positional inputs.")
        doc, staged = demo(example)
        if cwd:
            doc["cwd"] = str(cwd)
        if entry:
            doc["entry"] = entry
    else:
        doc = _source_doc(source, args, ns, entry, cwd)
        staged = {}
    if arguments is not None:
        doc["arguments"] = json.loads(json.dumps(arguments, allow_nan=False))
    if layout is not None:
        doc.update(read_layout(layout))
    if isinstance(files, (str, os.PathLike)):
        files = [files]
    if isinstance(files, dict):
        for name, value in files.items():
            staged[name] = (
                bytes(value) if isinstance(value, (bytes, bytearray)) else Path(value).read_bytes()
            )
    else:
        names = set()
        for path in files or ():
            path = Path(path).expanduser()
            name = os.path.normcase(path.name)
            if name in names:
                raise ValueError(
                    f"Use distinct filenames for staged data ({path.name}). "
                    "For duplicate names in different folders, preserve the tree and set cwd."
                )
            names.add(name)
            staged[path.name] = path.read_bytes()
    # If the caller supplies input copies, relative loaders read those copies
    # in a fresh run directory. Keep sibling imports anchored at the source.
    module_dir = ""
    if source is not None and metadata is None and cwd is None and staged:
        module_dir, doc["cwd"] = doc["cwd"], ""
    studio = Studio(
        doc, staged, ns, timeout=timeout, auto=auto, module_dir=module_dir, file_metadata=metadata
    )
    studio.pending_tabs = book
    studio.pending_view = view
    studio.plot_file = plot_file
    studio.starter = source is None and not any((ns, files, entry, cwd, layout, arguments)) and auto
    return studio, ns.get("original_figure") is source and source is not None


def _serve(studio, port, original, open_browser, block, print_url):
    try:
        editor = Editor(studio, port)
        if original and studio.initial:
            editor._input_figure = Path(studio.initial).read_bytes()
    except Exception:
        studio.close()
        raise
    if block is None:
        block = not _notebook()
    if print_url or (not open_browser and block):
        print("PyFigEdit", editor.url, flush=True)
    if open_browser:
        try:
            opened = webbrowser.open(editor.url)
        except webbrowser.Error:
            opened = False
        if not opened and not print_url:
            print("PyFigEdit", editor.url, flush=True)
    if block:
        editor.wait()
    return editor
