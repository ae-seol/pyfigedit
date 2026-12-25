"""Child Python interpreter. Only the parent may initialize it.

The wire uses a separate descriptor: plot code can print progress normally.
Process separation keeps source failures from replacing an existing document.
This is *not* a sandbox: submitted Python runs as the current user.
"""

from __future__ import annotations

import contextlib
import io
import json
import linecache
import os
import pickle
import queue
import sys
import threading
import time
import traceback
import warnings
from pathlib import Path


class Tail(io.TextIOBase):
    def __init__(self, limit=20000):
        self.text = ""
        self.limit = limit

    @property
    def encoding(self):
        return "utf-8"

    def write(self, value):
        self.text = (self.text + value[-self.limit :])[-self.limit :]
        return len(value)

    def flush(self):
        pass


class Runner:
    engine = None
    frame = 0
    split_view = False
    projection_notice = ""

    def start(self, doc, folder, files, cwd, initial, width=1500, module_dir="", **kw):
        import ast

        import matplotlib

        from .engine import FigureEngine
        from .identity import stale_ids, stale_placements, unit_changes
        from .inputs import resolve_inputs, stage_relative_inputs
        from .source import _choose_entry, build
        from .workspace import layout_targets, project

        matplotlib.use("Agg", force=True)
        from .preferences import register_fonts

        register_fonts()
        started = time.monotonic()
        self.doc = project(doc)
        self.files = files
        self.folder = Path(folder)
        directory = Path(cwd)
        paper = None
        if (
            not initial
            and files
            and directory.resolve() == self.folder.resolve()
        ):
            if not module_dir:
                from .author_cases import identify

                paper = identify(self.doc, self.folder, files)
            # Local modules still import from module_dir, but relative data
            # paths must resolve to private staged copies for scripts too.
            if not paper and not self.doc.get("cwd"):
                stage_relative_inputs(self.folder, self.doc["source"], files)
        if not directory.is_dir():
            raise FileNotFoundError(f"Working directory not found. {directory}")
        sys.path.insert(0, str(directory))
        os.chdir(directory)
        sys.argv = [str(directory / doc["filename"])]
        namespace = {}
        if initial:
            # Only the launching Python process creates this private file.
            # This argument is never taken from an HTTP request or project.
            with Path(initial).open("rb") as reader:
                namespace = pickle.load(reader)
        if (not initial and not paper and not self.doc.get("sheet")
                and (self.folder / "results.sqlite").is_file()):
            from .replay import optimized_source

            # Optimize the worker's execution copy only. The original lives
            # in self.doc for history, code generation, splitting and Save.
            doc = {**doc, "source": optimized_source(doc["source"])}
        selected = doc["entry"] or _choose_entry(ast.parse(doc["source"], filename=doc["filename"]))
        bindings = {}
        ns, info = resolve_inputs(
            folder,
            files,
            doc["source"],
            doc["arguments"],
            namespace,
            entry=selected,
            bindings=bindings,
        )
        filename = str(directory / doc["filename"])
        linecache.cache[filename] = (
            len(doc["source"]),
            None,
            doc["source"].splitlines(True),
            filename,
        )
        if self.doc.get("sheet"):
            # A saved page is declarative. Never execute embedded tab Python
            # when showing the page or its last saved previews.
            from matplotlib.figure import Figure
            from .source import BuildResult

            result = BuildResult(
                Figure(figsize=(180 / 25.4, 120 / 25.4), layout="none"), "make_figure", [], 1
            )
        else:
            from .author_runtime import paper_environment
            from .native3d import capture_vectors
            from .snapshot import defer_collection

            # Large generated renderers create a fully reachable graph.
            # Collecting its partially built axes repeatedly just rescans it.
            bulk_pair = (
                doc["source"].startswith('def make_figure(database="results.sqlite")')
                and len(doc["source"]) >= 40000
                and (self.folder / "results.sqlite").is_file()
            )
            with paper_environment(paper, self.folder) as variables, capture_vectors(), defer_collection(bulk_pair):
                result = build(
                    doc["source"],
                    doc["entry"],
                    doc["arguments"],
                    filename,
                    {**ns, **variables},
                    module_dir=module_dir,
                    numeric_plots=not paper and kw.get("transfer") != "replay",
                    figure_index=kw.get("figure_index"),
                )
            if paper:
                result.fig._pyfigedit_gallery_key = "paper:" + paper
        self.entry = result.entry
        self.plot_mapping = None
        if (
            not initial
            and not module_dir
            and directory.resolve() == self.folder.resolve()
            and (self.folder / "results.sqlite").is_file()
        ):
            from .plot_selection import template_mapping

            self.plot_mapping = template_mapping(self.doc, self.folder)
        # A one-shot transfer needs a numerical check, but no editable copy,
        # PNG or hit geometry. Preserve the dedicated table export for plots
        # that depend on its selection metadata and the regular edit engine.
        transfer = kw.get("transfer")
        from .native3d import projection_notice
        from .markers import compact_worker_lines, figure_markers
        from .snapshot import defer_collection

        notice = projection_notice(result.fig, doc["source"]) if transfer != "replay" else ""
        self.projection_notice = notice
        # A combined page also binds every placement to its child digest.
        # Keep the full engine's page validation for those exported functions.
        if not getattr(result.fig, "_pyfigedit_panels", None) and (
            transfer == "replay" or (transfer == "capture" and not self.plot_mapping)
        ):
            from matplotlib.backends.backend_agg import FigureCanvasAgg

            from .integrity import coordinates, native_views, transfer_line_records, verify_coordinates
            from .transport import capture

            fig = result.fig
            FigureCanvasAgg(fig)
            records = transfer_line_records(fig)
            with defer_collection(records is not None):
                baseline = coordinates(fig, records=records)
                if transfer == "capture":
                    self._pair = capture(fig, measure_only=True, transient=True)
                else:
                    FigureEngine._set_resolution(fig, width)
                    # Only errors and coordinates leave this draw, never pixels.
                    with figure_markers(fig, ordered=False):
                        fig.canvas.draw()
                integrity = verify_coordinates(fig, baseline, records=transfer_line_records(fig))
            return {
                "warnings": result.warnings,
                "scene": {
                    "integrity": integrity,
                    "nativeViews": native_views(fig),
                    "projectionNotice": notice,
                },
            }
        dense = any(len(ax.lines) >= 1000 for ax in result.fig.axes)
        bulk = dense or len(result.fig.axes) >= 6
        with defer_collection(bulk):
            if dense:
                compact_worker_lines(result.fig)
            self.engine = FigureEngine(result.fig, take_ownership=True)
        self.split_view = bool(getattr(result.fig, "_pfe_split_view", False))
        if kw.get("panels"):
            self.engine.set_panels(kw["panels"])
        anchors = self.engine.anchors
        # Structural names protect against silently applying a line edit to a
        # different series when the builder or the data's order has changed.
        previous = doc.get("anchors", {})
        edits = doc["edits"].copy()
        stale = stale_ids(previous, anchors, layout_targets(self.doc))
        stale.extend(stale_placements(edits, stale, anchors))
        for key in stale:
            edits.pop(key, None)
        with defer_collection(bulk):
            rendered = self.engine.render(edits, width=width)
        # A crop belongs to one accepted image, including on small plots
        # that do not use incremental geometry updates.
        self.frame += 1
        rendered["scene"] = {**rendered["scene"], "frame": self.frame}
        issues = result.warnings
        if notice:
            issues.append(notice)
            rendered["scene"]["projectionNotice"] = notice
        if stale:
            issues.extend(unit_changes(previous, anchors, stale))
            issues.append(
                "Skipped edits with changed units, missing or ambiguous targets. "
                + ", ".join(stale[:30])
            )
        return {
            **rendered,
            "entry": result.entry,
            "authorCase": paper,
            "plotKind": self.plot_mapping["settings"]["kind"] if self.plot_mapping else "",
            "warnings": issues,
            "inputs": info,
            "bindings": bindings,
            "figures": result.figures,
            "edits": edits,
            "stale": stale,
            "anchors": anchors,
            "buildMs": round((time.monotonic() - started) * 1000),
        }

    def dispatch(self, action, params):
        if action == "plot-open" and self.engine is None:
            from .data_plots import PlotReader

            self.reader = PlotReader(Path.cwd(), params["name"])
            return self.reader.inspect()
        if action == "plot-table":
            return self.reader.inspect(**params)
        if action == "plot-preview":
            return self.reader.preview(params["spec"])
        if action == "plot-finish":
            return self.reader.finish(params["preview"])
        if action == "start" and self.engine is None:
            # The clean verifier builds and draws the generated renderer only
            # once before its interpreter exits. Avoid rescanning that graph.
            if params.get("transfer") == "replay":
                from .snapshot import defer_collection

                with defer_collection(True):
                    return self.start(**params)
            return self.start(**params)
        if action == "capture" and hasattr(self, "_pair"):
            return self._pair
        if not self.engine:
            raise RuntimeError("Figure is not ready.")
        if action == "fonts":
            from .preferences import register_fonts

            return {"fonts": register_fonts()}
        if action == "render":
            base = params.pop("base", None)
            old = self.engine._cache
            result = self.engine.render(**params)
            if self.projection_notice and not params.get("preview"):
                result["scene"]["projectionNotice"] = self.projection_notice
            if params.get("preview"):
                if old and self.frame and base == self.frame:
                    _image_delta(result, old[2]["image"])
                return result
            self.frame += 1
            scene = result["scene"] = {**result["scene"], "frame": self.frame}
            if not self.split_view and len(scene["nodes"]) < 100:
                return result
            if old and base == self.frame - 1 and len(old[2]["nodes"]) == len(scene["nodes"]):
                previous = old[2]
                # A full replay can reconstruct the same large paths. Only
                # send a delta if the base still has the same IDs in order.
                pairs = zip(previous["nodes"], scene["nodes"])
                if all(a["id"] == b["id"] for a, b in pairs):
                    updates = [
                        b for a, b in zip(previous["nodes"], scene["nodes"])
                        if a is not b and a != b
                    ]
                else:
                    return result
                if len(updates) < len(scene["nodes"]):
                    del scene["nodes"], scene["bindings"]
                    result["updates"] = [_pack_geometry(node) for node in updates]
                    _image_delta(result, previous["image"])
            return result
        if action == "range":
            return self.engine.range_request(params["operation"])
        if action == "orbit":
            return self.engine.orbit(params["panel"], params["version"])
        if action == "pick3d":
            from .orbit import pick

            return pick(self.engine._frame, **params)
        if action == "layers":
            return self.engine.layers(params["ids"])
        if action == "selection_png":
            return self.engine.selection_png(**params)
        if action == "split_axes":
            from .split_axes import split
            return split(self.engine, params["doc"], params["plan"])
        if action == "notebook_panels":
            from .notebook_export import panel_plan
            from .split_axes import split

            plan = panel_plan(self.engine._frame)
            if plan:
                return split(self.engine, params["doc"], plan, notebook=True)
            return {}
        if action == "detail":
            frame = params.pop("frame", None)
            if frame is not None and frame != self.frame:
                return {"stale": True}
            return self.engine.detail(**params)
        if action == "measure":
            return self.engine.measure(params["edits"])
        if action == "panels":
            return self.engine.set_panels(params["previews"])
        if action == "panel_frame":
            from .snapshot import figure_snapshot, limit_callbacks

            fig = self.engine._compose(params["edits"])
            with limit_callbacks(fig):
                return figure_snapshot(fig, True)
        if action == "export":
            # The parent creates private snapshots from a running, reviewed
            # worker. No project path or uploaded bytes are deserialized here.
            files = params.pop("frames", {})
            if files:
                from matplotlib.backends.backend_agg import FigureCanvasAgg

                mounted = {}
                for name, path in files.items():
                    with Path(path).open("rb") as stream:
                        child = pickle.load(stream)
                    FigureCanvasAgg(child)
                    mounted[name] = child
                params["panels"] = mounted
            return self.engine.export(**params)
        if action == "database" and self.plot_mapping:
            from .plot_selection import plot_pair

            return plot_pair(self, {}, True, only_database=True)
        if action == "capture":
            from .transport import capture

            if self.plot_mapping and not params.get("preserve_ids"):
                from .plot_selection import plot_pair

                return plot_pair(self, params["edits"], params.get("points", False))

            return capture(
                self.engine._restore(),
                params["edits"],
                preserve_ids=params.get("preserve_ids", False),
                points=params.get("points", False),
                measure_only=True,
            )
        if action == "code":
            code = self.engine.code(self.doc, self.entry, params["edits"])
            if self.plot_mapping:
                from .plot_code import portable_plot

                direct = portable_plot(self.plot_mapping, params["edits"], self.engine._nodes)[0]
                if direct:
                    code["function"] = direct
            return code
        raise ValueError("Unknown render operation.")


def _pack_geometry(node):
    """Keep large hit paths lossless without serializing two JSON floats per point."""
    import base64
    import numpy as np

    field = "points" if "points" in node else "paths"
    paths = [node["points"]] if field == "points" else node.get("paths", [])
    sizes = [len(p) for p in paths]
    if sum(sizes) < 512 or len(sizes) > 128:
        return node
    data = np.concatenate(paths).astype("<f8", copy=False)
    packed = node.copy()
    del packed[field]
    packed["geometry64"] = [field, sizes, base64.b64encode(data.tobytes()).decode("ascii")]
    return packed


def _image_delta(result, previous):
    """Omit unchanged PNG strips above a local edit on a matching base frame."""
    image = result["scene"]["image"]
    prefix = 0
    while prefix + 4096 <= min(len(previous), len(image)) and (
        previous[prefix : prefix + 4096] == image[prefix : prefix + 4096]
    ):
        prefix += 4096
    if prefix:
        result["prefix"] = prefix
        result["scene"]["image"] = image[prefix:]


def _encode(value):
    return (
        json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
            "utf-8"
        )
        + b"\n"
    )


def missing_input(exc, folder=None):
    """Report an actionable staged name for Python and NumPy file loaders."""
    from .workspace import safe_name

    if not isinstance(exc, FileNotFoundError):
        return ""
    name = getattr(exc, "filename", None)
    if not name and str(exc).endswith(" not found."):
        # numpy.loadtxt and genfromtxt use a text-only FileNotFoundError.
        name = str(exc).removesuffix(" not found.")
    if not name:
        return ""
    candidate = Path(str(name))
    if candidate.is_absolute() and (not folder or candidate.parent != Path(folder)):
        return ""
    if not candidate.is_absolute() and len(candidate.parts) != 1:
        return ""
    try:
        return safe_name(candidate.name)
    except (ValueError, TypeError):
        return ""


def _commands(wire):
    """Read cancellation while Agg is drawing. Only the main thread touches figures."""
    inbox = queue.SimpleQueue()

    def receive():
        stop = None
        try:
            for line in wire:
                if line == b"cancel-detail\n":
                    if stop is not None:
                        stop.set()
                    continue
                stop = threading.Event()
                inbox.put((line, stop))
        finally:
            inbox.put(None)

    threading.Thread(target=receive, name="pyfigedit-input", daemon=True).start()
    return iter(inbox.get, None)


def main():
    wire_in = os.fdopen(os.dup(sys.stdin.fileno()), "rb")
    wire_out = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    with open(os.devnull, "rb") as empty:
        os.dup2(empty.fileno(), sys.stdin.fileno())
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    runner = Runner()
    for line, stop in _commands(wire_in):
        console = Tail()
        binary = b""
        collect = False
        try:
            cmd = json.loads(line)
            if cmd["action"] == "detail":
                cmd["params"]["stop"] = stop.is_set
            with (
                contextlib.redirect_stdout(console),
                contextlib.redirect_stderr(console),
                warnings.catch_warnings(record=True) as messages,
            ):
                warnings.simplefilter("default")
                # A source can also call ax.legend() itself before we inspect
                # the plot. Keep all unrelated warnings, including missing data.
                warnings.filterwarnings(
                    "ignore", r"^Legend does not support handles for QuadMesh instances\.(?:\nSee: .*)?$",
                    UserWarning,
                )
                answer = runner.dispatch(cmd["action"], cmd["params"])
                collect = (
                    cmd["action"] == "start" and runner.engine and runner.engine._screen is not None
                )
            if isinstance(answer, bytes):
                binary, answer = answer, {}
            if cmd["action"] in ("start", "render") and (
                len(answer.get("scene", {}).get("nodes", ())) >= 256
                or len(answer.get("updates", ())) >= 256
            ):
                from .scene_wire import pack_nodes
                from .snapshot import defer_collection

                with defer_collection(True):
                    if "updates" in answer:
                        answer = {**answer, "updates": pack_nodes(answer["updates"])}
                    else:
                        scene = answer["scene"]
                        answer = {**answer, "scene": {**scene, "nodes": pack_nodes(scene["nodes"])}}
            issues = answer.get("warnings", [])
            issues.extend(
                str(w.message)[:1200]
                for w in messages
                if not issubclass(w.category, (DeprecationWarning, ResourceWarning))
            )
            response = _encode(
                {
                    "ok": True,
                    "bytes": len(binary),
                    "data": {
                        **answer,
                        "warnings": list(dict.fromkeys(issues))[:35],
                        "log": console.text,
                    },
                }
            )
        except BaseException as exc:
            binary = b""
            detail = traceback.format_exc()[-18000:]
            response = _encode(
                {
                    "ok": False,
                    "error": f"{type(exc).__name__} · {exc}"[:2500],
                    "missing": missing_input(exc, getattr(runner, "folder", None)),
                    "trace": detail,
                    "log": console.text,
                }
            )
        try:
            wire_out.write(response)
            if binary:
                wire_out.write(binary)
            wire_out.flush()
            # The initial Figure and its construction cycles can be large.
            # Release them while the browser decodes the first frame.
            if collect:
                import gc

                gc.collect()
        except (BrokenPipeError, OSError):
            return


if __name__ == "__main__":
    main()
