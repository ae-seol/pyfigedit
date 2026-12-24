"""Session transactions shared by the HTTP API and the Python entry point."""

from __future__ import annotations

import copy
import os
import pickle
import platform
import re
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import __version__
from .process import Worker
from .import_session import ImportSession
from .styles import catalog, style_edits
from .workspace import (
    DEMOS,
    Workspace,
    demo,
    layout_only,
    layout_targets,
    project,
    read_layout,
    sanitize_edits,
)


def _unpack_geometry(node):
    if "geometry64" not in node:
        return node
    import base64
    import numpy as np

    full = node.copy()
    field, sizes, payload = full.pop("geometry64")
    coords = np.frombuffer(base64.b64decode(payload, validate=True), dtype="<f8").reshape(-1, 2)
    if sum(sizes) != len(coords):
        raise ValueError("Incomplete selection geometry.")
    paths = [chunk.tolist() for chunk in np.split(coords, np.cumsum(sizes)[:-1])]
    full[field] = paths[0] if field == "points" else paths
    return full


@dataclass
class Active:
    worker: Worker
    directory: Path
    files: list
    document: dict
    result: dict
    ambient: bool

    @property
    def token(self):
        return self.worker.session


@lru_cache(maxsize=1)
def capabilities():
    import matplotlib as mpl
    import numpy as np
    from .author_cases import KEYS as paper_keys
    from .gallery import gallery_items
    from .preferences import journal_fonts

    colors = []
    for name in sorted(mpl.colormaps, key=str.casefold):
        if name.endswith("_r"):
            continue
        samples = mpl.colormaps[name](np.linspace(0, 1, 12))
        colors.append({"name": name, "colors": [mpl.colors.to_hex(c) for c in samples]})
    fonts = journal_fonts()
    channel = os.environ.get("PYFIGEDIT_CHANNEL", "")
    build = os.environ.get("PYFIGEDIT_BUILD", "")
    return {
        "version": __version__,
        "channel": channel if channel in ("work", "release") else "",
        "build": build if re.fullmatch(r"[a-zA-Z0-9_.-]{1,72}", build) else "",
        "python": platform.python_version(),
        "matplotlib": mpl.__version__,
        "catalog": catalog(),
        "fonts": fonts,
        "colormaps": colors,
        "demos": gallery_items(DEMOS),
        "paperCount": len(paper_keys),
    }


class Studio:
    def __init__(
        self,
        doc=None,
        files=None,
        namespace=None,
        timeout=120,
        auto=True,
        module_dir="",
        file_metadata=None,
    ):
        if timeout <= 0:
            raise ValueError("Timeout must be positive.")
        self.timeout = timeout
        self.launch_dir = Path.cwd().resolve()
        self.workspace = Workspace()
        self.imports = ImportSession()
        self._lock = threading.RLock()
        self.closed = False
        self.active = None
        self._candidate = None
        self.auto = auto
        self.initial = ""
        self.documents = None
        self.tab_id = "main"
        self.revision = 0
        self._mounted = {}
        self.split_check = None
        if doc is None:
            doc, defaults = demo("spectrum")
            files = {**defaults, **(files or {})}
        self.info = project(doc)
        self.module_dir = module_dir
        self._input_file = self.info["filename"]
        try:
            if files or file_metadata:
                self.workspace.replace(files or {}, file_metadata)
            if namespace:
                path = self.workspace.root / ".python-input"
                try:
                    with path.open("wb") as writer:
                        from .snapshot import figure_snapshot, limit_callbacks

                        original = namespace.get("original_figure")
                        if (
                            original is not None
                            and hasattr(original, "axes")
                            and hasattr(original, "savefig")
                        ):
                            with limit_callbacks(original) as calibrated:
                                writer.write(figure_snapshot(namespace, calibrated))
                        else:
                            pickle.dump(namespace, writer, protocol=pickle.HIGHEST_PROTOCOL)
                except Exception as exc:
                    raise ValueError(
                        "Cannot transfer Python inputs. Open connections and files inside the function."
                    ) from exc
                self.initial = str(path)
        except Exception:
            self.workspace.close()
            raise

    def _state(self):
        active = self.active
        if not active:
            return {"session": "", "project": self.info, "ambient": bool(self.initial)}
        return {
            "session": active.token,
            "project": active.document,
            **active.result,
            "ambient": active.ambient,
        }

    def add_font(self, name, raw):
        from .preferences import add_font

        with self._lock:
            self._editable()
            result = add_font(name, raw)
            capabilities.cache_clear()
            if self.active:
                self.active.worker.call("fonts")
            return result

    def bootstrap(self):
        from .preferences import defaults

        with self._lock:
            return {
                **capabilities(),
                "defaults": defaults(),
                **self._state(),
                "launchDir": str(self.launch_dir),
                "auto": self.auto and self.active is None,
                "starter": bool(getattr(self, "starter", False) and self.active is None),
                "plotFile": getattr(self, "plot_file", None) if self.active is None else None,
                "files": self.workspace.entries(),
                "missing": self.workspace.missing_names(),
                "timeout": self.timeout,
            }

    def _retire(self, old):
        if old:
            old.worker.close()
            self.workspace._drop(old.directory)

    def _check(self, token):
        current = self.active
        if not current or current.token != token:
            raise ValueError("Figure changed. Refresh this session.")
        return current

    def _editable(self):
        if self.closed:
            raise RuntimeError("Editor closed.")
        if self._candidate:
            raise RuntimeError("A plot is already running.")

    def _worker_inputs(self, doc, directory, files):
        destination = (
            Path(doc["cwd"]).expanduser()
            if doc["cwd"]
            else (directory if files else self.launch_dir)
        )
        if not destination.is_absolute():
            destination = self.launch_dir / destination
        return {
            "doc": doc,
            "folder": str(directory),
            "files": files,
            "initial": self.initial,
            "cwd": str(destination),
            "module_dir": self.module_dir if doc["filename"] == self._input_file else "",
        }

    def _prepare_renderer(self, worker=None):
        if worker is None:
            worker = Worker(self.workspace.root, self.timeout, rendering=True)
        try:
            directory, files = self.workspace.snapshot()
        except BaseException:
            worker.close()
            raise
        return worker, directory, files

    def _transfer(self, *, replay=False, verifier=None, figure_index=None):
        """One-shot conversion in a fresh interpreter, with no interactive session."""
        from .transport import transfer_contract

        if not self.auto or self.info["edits"] or self.info.get("sheet"):
            result = self.run(width=900)
            return transfer_contract(result["scene"], result.get("warnings", ())), (
                None if replay else self.capture(result["session"])
            )
        self._editable()
        worker, directory, files = self._prepare_renderer(verifier)
        try:
            result = worker.call(
                "start",
                **self._worker_inputs(self.info, directory, files),
                width=900,
                transfer="replay" if replay else "capture",
                figure_index=figure_index,
            )
            contract = transfer_contract(result["scene"], result.get("warnings", ()))
            return contract, None if replay else worker.call("capture", edits={})
        finally:
            worker.close()
            self.workspace._drop(directory)

    def run(self, doc=None, width=1500, *, _renderer=None):
        """Compile in a candidate worker and swap only after its first frame succeeds."""
        with self._lock:
            self._editable()
            if doc is None:
                if not self.auto or self.active is not None:
                    raise ValueError("Click Run manually.")
                doc = self.info
            self.auto = False
            doc = project(doc)
            reserved = self.documents.take_renderer(self) if self.documents else _renderer
            worker, directory, files = self._prepare_renderer(reserved)
            self._candidate = worker
        try:
            mounted = {}
            previews = (
                self.documents.previews(doc["edits"], mounted)
                if self.documents and doc.get("sheet")
                else {}
            )
            result = worker.call(
                "start",
                panels=previews,
                **self._worker_inputs(doc, directory, files),
                width=width,
            )
            if self.split_check and doc["source"] == self.info["source"]:
                scene = result["scene"]
                if (scene["integrity"]["digest"] != self.split_check["digest"]
                        or len(scene.get("nativeViews", ())) != self.split_check["native3D"]):
                    raise ValueError("Split panel replay changed its data or dimensionality.")
            doc["edits"] = result.pop("edits")
            anchors = result.pop("anchors")
            previous = doc["anchors"]
            # Old projects kept one set of anchors for all their history.
            # Preserve the pinned object's identity before replacing the map.
            for row in doc.get("checkpoints", ()):
                if "anchors" not in row:
                    row["anchors"] = {
                        k: previous[k] for k in layout_targets(row) if k in previous
                    }
            if doc.get("history"):
                from .identity import stale_ids

                for side, steps in doc["history"].items():
                    valid = [s for s in steps if not stale_ids(previous, anchors, layout_targets(s))]
                    if len(valid) != len(steps):
                        result["warnings"].append(f"Skipped {len(steps)-len(valid)} unmatched {side} steps.")
                        doc["history"][side] = valid
            doc["anchors"] = anchors
            self._prune(doc, result)
            with self._lock:
                if self.closed or self._candidate is not worker or worker.closed:
                    raise RuntimeError("Execution canceled.")
                old = self.active
                self.active = Active(worker, directory, files, doc, result, bool(self.initial))
                self.split_check = None
                self.info = doc
                self.revision += 1
                self._mounted = mounted
                self._candidate = None
                answer = {**self._state(), "files": files}
        except BaseException:
            worker.close()
            with self._lock:
                if self._candidate is worker:
                    self._candidate = None
                self.workspace._drop(directory)
            raise
        self._retire(old)
        return answer

    @staticmethod
    def _prune(doc, result):
        present = {n["id"] for n in result["scene"]["nodes"]} - set(result.get("stale", []))
        groups = copy.deepcopy(doc["groups"])
        while True:
            valid = present | {g["id"] for g in groups}
            for g in groups:
                g["children"] = [k for k in g["children"] if k in valid]
            kept = [g for g in groups if g["children"]]
            if len(kept) == len(groups):
                break
            groups = kept
        doc.update(
            groups=groups,
            locked=[k for k in doc["locked"] if k in valid],
            names={k: v for k, v in doc["names"].items() if k in valid},
        )

    def cancel(self):
        with self._lock:
            worker = self._candidate
            if worker is not None:
                self._candidate = None
        if worker:
            worker.close()
        return {"cancelled": bool(worker)}

    def stage_example(self, which, width=1500):
        example, files = demo(which)
        with self._lock:
            self._editable()
            self.workspace.replace(files)
            self.info = example
            self.initial = ""
            self.module_dir = ""
        return self.run(example, width)

    def open_project(self, raw):
        with self._lock:
            self._editable()
            doc, missing = self.workspace.import_project(raw)
            old = self.active
            self.active = None
            self.info = doc
            self.initial = ""
            self.module_dir = ""
            self.auto = False
        self._retire(old)
        return {
            "project": doc,
            "files": self.workspace.entries(),
            "missing": missing,
            "session": "",
            "ambient": False,
        }

    def render(
        self,
        session,
        edits,
        width=1500,
        preview=False,
        meta=None,
        include_ranges=False,
        *,
        base=None,
    ):
        edits = sanitize_edits(edits)
        with self._lock:
            current = self._check(session)
            changes = {
                k: meta[k]
                for k in ("groups", "locked", "name", "names", "preset", "palette", "customColors")
                if meta and k in meta
            }
            # The running session already validated the source, anchors and
            # history. Validate only client-supplied values during gestures.
            if changes:
                checked = project(changes)
                changes = {key: checked[key] for key in changes}
            proposed = {**current.document, **changes, "edits": edits}
            previous = current.result["scene"]
            prior = previous.get("frame")
        if proposed.get("sheet") and self.documents:
            known = dict(self._mounted)
            changes = self.documents.previews(edits, known)
            if changes:
                current.worker.call("panels", previews=changes)
                self._mounted = known
        response = current.worker.call(
            "render",
            edits=edits,
            width=width,
            preview=bool(preview),
            include_ranges=bool(include_ranges),
            base=prior if not preview or (type(base) is int and base == prior) else None,
        )
        if not preview:
            scene = response["scene"]
            if "updates" in response:
                updates = {n["id"]: _unpack_geometry(n) for n in response["updates"]}
                scene = {
                    **scene,
                    "bindings": previous["bindings"],
                    "nodes": [updates.get(n["id"], n) for n in previous["nodes"]],
                }
                if "prefix" in response:
                    scene["image"] = previous["image"][: response["prefix"]] + scene["image"]
                if type(base) is not int or base != prior:
                    response.pop("prefix", None)
                    response.pop("updates")
                    response["scene"] = scene
            with self._lock:
                self._check(session)
                current.document = proposed
                self.revision += 1
                self.info = proposed
                current.result = {
                    **current.result,
                    "scene": scene,
                    "ms": response["ms"],
                }
        return response

    def range_request(self, session, operation):
        with self._lock:
            current = self._check(session)
        return current.worker.call("range", operation=operation)

    def style(
        self,
        session,
        preset=None,
        palette=None,
        column=None,
        targets=None,
        by_label=False,
        line_cycle=None,
        marker_cycle=None,
        typography=None,
        keep_colors=False,
    ):
        with self._lock:
            current = self._check(session)
            nodes = current.result["scene"]["nodes"]
        if targets is not None:
            targets = set(targets)
            targets.update(n["id"] for n in nodes if n.get("parent") in targets)
        return {
            "patch": style_edits(
                nodes,
                preset=preset,
                palette=palette,
                column=column,
                targets=targets,
                by_label=by_label,
                line_cycle=line_cycle,
                marker_cycle=marker_cycle,
                typography=typography,
                keep_colors=keep_colors,
            )
        }

    def capture(self, session, *, points=False):
        with self._lock:
            current = self._check(session)
            edits = current.document["edits"]
        if current.document.get("sheet") and self.documents:
            if points:
                raise ValueError("Export one source tab for SQL-readable rows.")
            return self.documents.capture_page(current)
        # Cache a compact capture across repeated page edits. Dragging the
        # placed figure must never re-query the original experiment.
        prior = getattr(current, "frozen", None)
        if not points and prior is not None and prior[0] == edits:
            return prior[1]
        raw = current.worker.call("capture", edits=edits, points=points)
        if not points and len(raw) <= 32 * 1024**2:
            current.frozen = (edits, raw)
        return raw

    def generate(self, session):
        from .calls import include_call

        with self._lock:
            current = self._check(session)
            edits = current.document["edits"]
        if current.result.get("authorCase") or (current.document.get("sheet") and self.documents):
            import io
            from zipfile import ZipFile

            with ZipFile(io.BytesIO(self.capture(session))) as z:
                source = z.read("figure.py").decode("utf8")
            code = {
                "usesResults": True,
                "entry": "make_figure",
                "paste": source,
                "function": source,
                "edited": source,
                "compact_function": source,
                "compact": source,
                "extra": [],
                "compact_extra": [],
            }
            if current.result.get("authorCase"):
                from .artists import generate_code

                code["layout"] = generate_code(edits, nodes=current.result["scene"]["nodes"])
                return include_call(code, current.document, current.result)
            return code
        code = current.worker.call("code", edits=edits)
        return include_call(code, current.document, current.result)

    def save_layout(self, session):
        with self._lock:
            return layout_only(self._check(session).document)

    def match_layout(self, session, value):
        """Match a layout without changing the running plot or executing code.

        The browser commits this proposal as a single undoable render.
        """
        from .identity import stale_ids, stale_placements, unit_changes

        settings = read_layout(value)
        with self._lock:
            current = self._check(session)
            available = current.document["anchors"]
            stale = stale_ids(settings["anchors"], available, layout_targets(settings))
            stale.extend(stale_placements(settings["edits"], stale, available))
            messages = unit_changes(settings.pop("anchors"), available, stale)
            for key in stale:
                settings["edits"].pop(key, None)
            ids = set(available) | {key for key in settings["edits"] if key.startswith("new:")}
            self._prune(
                settings, {"scene": {"nodes": [{"id": key} for key in ids]}, "stale": stale}
            )
        return {
            "settings": settings,
            "stale": stale,
            **({"unitChanges": messages} if messages else {}),
        }

    def pick3d(self, session, panel, point, scale):
        with self._lock:
            active = self._check(session)
        return active.worker.call("pick3d", panel=panel, point=point, scale=scale)

    def orbit(self, session, panel, version):
        if not isinstance(panel, str) or type(version) is not int:
            raise ValueError("Choose a 3D view.")
        with self._lock:
            current = self._check(session)
        return current.worker.call("orbit", panel=panel, version=version)

    def layers(self, session, ids):
        with self._lock:
            current = self._check(session)
        return current.worker.call("layers", ids=ids)

    def selection_png(self, session, ids):
        with self._lock:
            current = self._check(session)
        tiles = None
        if current.document.get("sheet") and self.documents:
            tiles = self.documents.detail_tiles(current, [0,0,1,1], 4200, ids)
        return current.worker.call("selection_png", ids=ids, tiles=tiles)

    def detail(self, session, box, width, *, frame=None, detail_id=None, supersedes=None):
        for token in (detail_id, supersedes):
            if token is not None and (not isinstance(token, str) or not 1 <= len(token) <= 64):
                raise ValueError("Invalid zoom request ID.")
        if (not isinstance(box,list) or len(box)!=4
                or not all(type(v) in (int,float) and 0 <= v <= 1.000001 for v in box)):
            raise ValueError("Invalid zoom region.")
        with self._lock:
            current = self._check(session)
            # Avoid preparing expensive child tiles for an obsolete page.
            # The worker checks again in case a render wins the race.
            if frame is not None and (type(frame) is not int or frame != current.result["scene"].get("frame")):
                return {"stale": True}
        tiles = None
        if current.document.get("sheet") and self.documents:
            tiles = self.documents.detail_tiles(current, box, min(width,24000))
            if tiles is None:
                return None
        return current.worker.call(
            "detail", box=box, width=width, frame=frame, tiles=tiles, optional_detail=True,
            detail_id=detail_id, supersedes=supersedes,
        )

    def measure(self, session):
        with self._lock:
            current = self._check(session)
        return current.worker.call("measure", edits=current.document["edits"])

    def export(self, session, **options):
        with self._lock:
            current = self._check(session)
            edits = current.document["edits"]
        if current.document.get("sheet") and self.documents:
            return self.documents.print_page(current, options)
        return current.worker.call("export", edits=edits, **options)

    def bundle(self, session):
        from .bundle import make_bundle

        with self._lock:
            current = self._check(session)
            if current.ambient:
                raise ValueError(
                    "Live Python objects cannot be exported to ZIP. Copy the function and pass the original inputs."
                )
            code = self.generate(session)
            if current.result.get("authorCase"):
                import io
                import tempfile
                from zipfile import ZipFile

                # The edited callable reads the frozen data, while the
                # manifest still identifies the unchanged author source.
                with (
                    tempfile.TemporaryDirectory() as temp,
                    ZipFile(io.BytesIO(self.capture(session))) as z,
                ):
                    folder = Path(temp)
                    for item in current.files:
                        name = item["name"]
                        (folder / name).write_bytes((current.directory / name).read_bytes())
                    (folder / "results.sqlite").write_bytes(z.read("results.sqlite"))
                    db = {"name": "results.sqlite", "variable": "results", "mode": "auto"}
                    return make_bundle(
                        current.document,
                        code["edited"],
                        "make_figure",
                        folder,
                        [*current.files, db],
                    )
            return make_bundle(
                current.document,
                code["edited"],
                current.result["entry"],
                current.directory,
                current.files,
            )

    def close(self):
        with self._lock:
            if self.closed:
                return
            self.closed = True
            candidate = self._candidate
            self._candidate = None
            active = self.active
        if candidate:
            candidate.close()
        if self.documents:
            spare = self.documents.take_renderer(self)
            if spare:
                spare.close()
        if active:
            active.worker.close()
        self.imports.close()
        self.workspace.close()
