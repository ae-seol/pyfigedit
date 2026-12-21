"""A local editor window owns independent workers, drafts and page links."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import secrets
import tempfile
import threading
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

from .studio import Studio
from .workspace import MAX_BYTES, MAX_TEXT, Workspace, demo, load_json, project

BOOK = "pyfigedit/tabs/1"
MAX_TABS = 32
MAX_BOOK = MAX_BYTES + MAX_TEXT + 1024**2
TAB_ID = re.compile(r"[a-z0-9_-]{1,64}")


def references(edits):
    return list(dict.fromkeys(p["sourceTab"] for p in edits.values() if p.get("kind") == "panel"))


def versions(doc):
    yield doc["edits"]
    for stack in doc.get("history", {}).values():
        for row in stack:
            yield row["edits"]


def unpack_book(raw):
    """Decode validated, bounded nested per-tab archives. No Python is run."""
    if len(raw) > MAX_BOOK:
        raise ValueError("Project archive is too large.")
    if not raw.startswith(b"PK"):
        return None
    with ZipFile(io.BytesIO(raw)) as z:
        entries = z.namelist()
        if "workbook.json" not in entries:
            return None
        if (
            len(entries) > 2 * MAX_TABS + 1
            or len(set(entries)) != len(entries)
            or z.getinfo("workbook.json").file_size > MAX_TEXT
            or sum(item.file_size for item in z.infolist()) > MAX_BOOK
        ):
            raise ValueError("Invalid project archive.")
        book = load_json(z.read("workbook.json"))
        tabs = book.get("tabs")
        if (
            book.get("schema") != BOOK
            or not isinstance(tabs, list)
            or not 1 <= len(tabs) <= MAX_TABS
            or not all(isinstance(k, str) and TAB_ID.fullmatch(k) for k in tabs)
            or len(set(tabs)) != len(tabs)
            or book.get("active") not in tabs
        ):
            raise ValueError("Invalid tab list.")
        allowed = {"workbook.json"} | {
            f"{name}/{k}.{ext}" for k in tabs for name, ext in (("tabs", "zip"), ("views", "png"))
        }
        if set(entries) - allowed:
            raise ValueError("Unexpected file in project.")
        result = {}
        total = 0
        for key in tabs:
            part = z.read(f"tabs/{key}.zip")
            with ZipFile(io.BytesIO(part)) as child:
                total += sum(i.file_size for i in child.infolist())
            if total > MAX_BOOK:
                raise ValueError("Expanded project exceeds 525 MiB.")
            doc, files, meta = Workspace.unpack_project(part)
            view = None
            if f"views/{key}.png" in entries:
                png = z.read(f"views/{key}.png")
                if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) > 48 * 1024**2:
                    raise ValueError("Invalid saved thumbnail.")
                view = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
            result[key] = (doc, files, meta, view)
        for key, (doc, files, meta, _) in result.items():
            if doc.get("sheet") and (files or meta):
                raise ValueError("A page cannot contain executable input files.")
            for edits in versions(doc):
                for ref in references(edits):
                    if not doc.get("sheet") or ref not in result or result[ref][0].get("sheet"):
                        raise ValueError("Invalid panel source.")
        return book["active"], result


def _tab_id():
    return "tab-" + secrets.token_hex(8)


def image_input(name, raw):
    from PIL import Image

    from .workspace import safe_name

    name = safe_name(name)
    with Image.open(io.BytesIO(raw)) as pixels:
        if pixels.width * pixels.height > 45_000_000 or pixels.format not in (
            "PNG",
            "JPEG",
            "TIFF",
            "WEBP",
        ):
            raise ValueError("Choose a PNG, JPEG, WEBP or TIFF up to 45 megapixels.")
        pixels.verify()
    source = """def make_figure(pixels):
    import matplotlib.pyplot as plt
    height, width = pixels.shape[:2]
    fig = plt.figure(figsize=(7.0*width/max(width,height), 7.0*height/max(width,height)), layout="none")
    ax = fig.add_axes([0,0,1,1])
    ax.set_gid("image")
    ax.imshow(pixels, cmap="gray", gid="image.pixels")
    ax.set_axis_off()
    return fig
"""
    return (
        project({"source": source, "name": Path(name).stem, "entry": "make_figure"}),
        {name: raw},
        {name: {"mode": "image", "variable": "pixels"}},
    )


def result_input(raw):
    if not raw.startswith(b"PK"):
        return None
    with ZipFile(io.BytesIO(raw)) as z:
        if sorted(z.namelist()) != ["figure.py", "results.sqlite"]:
            if "CREDIT.txt" in z.namelist():
                from .author_cases import downloaded_original

                return downloaded_original(raw)
            return None
        if (
            z.getinfo("figure.py").file_size > MAX_TEXT
            or z.getinfo("results.sqlite").file_size > MAX_BYTES
        ):
            raise ValueError("Input too large.")
        doc = project(
            {
                "source": z.read("figure.py").decode("utf8"),
                "filename": "figure.py",
                "name": "Results",
                "entry": "make_figure",
            }
        )
        return doc, {"results.sqlite": z.read("results.sqlite")}, {}


class Documents:
    def __init__(self, root):
        self.lock = threading.RLock()
        self.root = root
        self.primary = root
        self.tabs = {}
        self.saved_views = {}
        self._thumbs = {}
        self._pair_views = {}
        self._register("main", root)
        if getattr(root, "pending_view", None):
            self.saved_views["main"] = root.pending_view
            root.pending_view = None
        initial = getattr(root, "pending_tabs", None)
        if initial:
            self._import(*initial, root=root)
            root.pending_tabs = None

    def _register(self, key, studio):
        studio.documents = self
        studio.tab_id = key
        self.tabs[key] = studio

    def get(self, key):
        with self.lock:
            if key not in self.tabs:
                raise ValueError("This tab is no longer open.")
            return self.tabs[key]

    def thumbnail(self, key, studio):
        if studio.info.get("sheet"):
            return ""
        active = studio.active
        rev = (active.token, studio.revision) if active else ("saved", 0)
        prior = self._thumbs.get(key)
        if prior and prior[0] == rev:
            return prior[1]
        value = active.result["scene"]["image"] if active else self.saved_views.get(key)
        if not value:
            return ""
        from PIL import Image

        with Image.open(io.BytesIO(base64.b64decode(value.split(",", 1)[1]))) as thumb:
            if thumb.width * thumb.height > 12_000_000:
                raise ValueError("Invalid preview size.")
            thumb.thumbnail((160, 98), Image.Resampling.BILINEAR)
            stream = io.BytesIO()
            thumb.save(stream, format="PNG")
        image = "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode("ascii")
        self._thumbs[key] = (rev, image)
        return image

    def info(self):
        with self.lock:
            return [
                {
                    "id": k,
                    "name": s.info["name"],
                    "ready": bool(s.active),
                    "sheet": bool(s.info.get("sheet")),
                    "transfer": getattr(s, "transfer_example", False),
                    "thumb": self.thumbnail(k, s),
                }
                for k, s in self.tabs.items()
            ]

    def state(self, key):
        studio = self.get(key)
        out = studio.bootstrap()
        out.update(tab=key, tabs=self.info())
        if not studio.active and key in self.saved_views:
            out["savedView"] = self.saved_views[key]
        return out

    def create(self, kind, example=None):
        with self.lock:
            if len(self.tabs) >= MAX_TABS:
                raise ValueError("Close a tab before opening another.")
            key = _tab_id()
            if kind == "example":
                doc, files = demo(example)
            elif kind in ("blank", "page"):
                n = 1 + sum(s.info.get("sheet", False) for s in self.tabs.values())
                doc = {
                    "name": f"Figure {n}" if kind == "page" else "Untitled",
                    "sheet": kind == "page",
                }
                files = {}
            else:
                raise ValueError("Choose a blank page, source or example.")
            studio = Studio(doc, files, timeout=self.root.timeout, auto=kind != "blank")
            studio.transfer_example = kind == "example" and (
                example.startswith("paper:") or example in ("scriptlab", "scriptlab-edited")
            )
            self._register(key, studio)
            return self.state(key)

    def _import(self, active, records, root=None):
        with self.lock:
            if len(self.tabs) + len(records) - int(root is not None) > MAX_TABS:
                raise ValueError("This project needs more tabs than are available.")
            mapping = {
                key: ("main" if key == active and root is not None else _tab_id())
                for key in records
            }
            created = {}
            try:
                for key, (doc, files, meta, view) in records.items():
                    for edits in versions(doc):
                        for item in edits.values():
                            if item.get("kind") == "panel":
                                item["sourceTab"] = mapping[item["sourceTab"]]
                    if key == active and root is not None:
                        root.info = project(doc)
                        root.auto = bool(doc.get("sheet"))
                        continue
                    created[mapping[key]] = Studio(
                        doc,
                        files,
                        timeout=self.root.timeout,
                        file_metadata=meta,
                        auto=bool(doc.get("sheet")),
                    )
            except Exception:
                for studio in created.values():
                    studio.close()
                raise
            for key, studio in created.items():
                self._register(key, studio)
            for key, (_, _, _, view) in records.items():
                if view:
                    self.saved_views[mapping[key]] = view
            return mapping[active]

    def image(self, name, raw):
        doc, files, meta = image_input(name, raw)
        with self.lock:
            if len(self.tabs) >= MAX_TABS:
                raise ValueError("Close a tab before opening another.")
            key = _tab_id()
            studio = Studio(doc, files, file_metadata=meta)
            self._register(key, studio)
            return self.state(key)

    def plot(self, settings, database):
        from .data_plots import drawing_project

        doc = drawing_project(settings)
        with self.lock:
            if len(self.tabs) >= MAX_TABS:
                raise ValueError("Close a tab before opening another.")
            key = _tab_id()
            studio = Studio(doc, {"results.sqlite": database}, timeout=self.root.timeout)
            self._register(key, studio)
            return self.state(key)

    def remember_pair(self, raw, image):
        """Remember a few exact ZIP previews in this editor only, without bloating shared DBs."""
        if not image or len(image) > 2 * 1024**2:
            return
        key = hashlib.sha256(raw).digest()
        with self.lock:
            self._pair_views.pop(key, None)
            self._pair_views[key] = image
            if len(self._pair_views) > 4:
                self._pair_views.pop(next(iter(self._pair_views)))

    def load(self, raw):
        pair = result_input(raw)
        if pair:
            with self.lock:
                view = (
                    self._pair_views.get(hashlib.sha256(raw).digest()) if self._pair_views else None
                )
            key = self._import("plot", {"plot": (*pair, view)})
            return self.state(key)
        book = unpack_book(raw)
        if book is None:
            book = ("plot", {"plot": Workspace.unpack_project(raw, include_preview=True)})
        key = self._import(*book)
        return self.state(key)

    def remove(self, key):
        with self.lock:
            if len(self.tabs) == 1:
                raise ValueError("Keep one tab open or quit the editor.")
            target = self.get(key)
            for studio in self.tabs.values():
                if studio is not target and key in references(studio.info["edits"]):
                    raise ValueError(
                        "Remove this panel from its page before closing the source tab."
                    )
            del self.tabs[key]
            if target is self.primary and (
                getattr(target, "starter", False) or getattr(target, "plot_file", None)
            ):
                self.primary = next(iter(self.tabs.values()))
            self.saved_views.pop(key, None)
            self._thumbs.pop(key, None)
        target.close()
        return self.info()

    def panel_sources(self, edits):
        for key in references(edits):
            studio = self.get(key)
            if studio.info.get("sheet"):
                raise ValueError("Choose a source figure instead of nesting pages.")
            yield key, studio

    def previews(self, edits, known):
        changed = {}
        for key, studio in self.panel_sources(edits):
            with studio._lock:
                active = studio.active
                serial = (active.token, studio.revision) if active else ("saved", 0)
                if known.get(key) == serial:
                    continue
                if active:
                    scene = active.result["scene"]
                    image = scene["image"]
                    integrity = scene.get("integrity", {})
                else:
                    image = self.saved_views.get(key)
                    integrity = {}
                if not image:
                    raise ValueError(f"Run {studio.info['name']} before placing it.")
                sizes = []
                if active:
                    sizes = [
                        item["props"]["size"]
                        for item in scene["nodes"]
                        if item["kind"]
                        in (
                            "text",
                            "note",
                            "annotation",
                            "title",
                            "xlabel",
                            "ylabel",
                            "zlabel",
                            "ticks",
                            "legend",
                            "pointlabel",
                        )
                        and item["props"].get("visible", True)
                        and item["props"].get("text", "x")
                        and item["props"].get("size")
                    ]
                changed[key] = {
                    "image": image,
                    "integrity": integrity,
                    "minFont": min(sizes) if sizes else None,
                    "width": scene["nodes"][0]["props"]["width"] if active else None,
                }
                known[key] = serial
        return changed

    def _running(self, edits):
        for key, studio in self.panel_sources(edits):
            with studio._lock:
                if not studio.active:
                    raise ValueError(
                        f"Open {studio.info['name']} and click Run before exporting the page."
                    )
                yield key, studio, studio.active

    def print_page(self, active, options):
        # A private child-to-child transfer preserves native artists for PDF and SVG.
        # Only worker output is used. Neither archive data nor HTTP-supplied paths
        # are ever used as serialized Python input.
        with tempfile.TemporaryDirectory(prefix="pfe-print-") as directory:
            frames = {}
            for key, _, item in self._running(active.document["edits"]):
                payload = item.worker.call("panel_frame", edits=item.document["edits"])
                path = Path(directory) / f"{key}.frame"
                path.write_bytes(payload)
                frames[key] = str(path)
            return active.worker.call(
                "export", edits=active.document["edits"], frames=frames, **options
            )

    def capture_page(self, active):
        from .page_export import combine

        doc = active.document
        parts = {}
        for key, studio, source in self._running(doc["edits"]):
            parts[key] = (studio.info["name"], studio.capture(source.token))
        return combine(doc, parts)

    @staticmethod
    def _single(studio, doc, preview=None):
        if studio.initial:
            if not studio.active:
                raise ValueError("Run the notebook figure before saving it.")
            if doc["source"] != studio.active.document["source"]:
                raise ValueError("Run the changed notebook source before saving.")
            frozen = studio.active.worker.call("capture", edits={}, preserve_ids=True)
            with ZipFile(io.BytesIO(frozen)) as archive:
                pair = Workspace()
                try:
                    pair.stage("results.sqlite", archive.read("results.sqlite"))
                    portable = {
                        **doc,
                        "filename": "figure.py",
                        "cwd": "",
                        "entry": "make_figure",
                        "arguments": {},
                        "source": archive.read("figure.py").decode("utf8"),
                    }
                    return pair.archive(portable, True, preview=preview)
                finally:
                    pair.close()
        return studio.workspace.archive(doc, True, preview=preview)

    def archive(self, active, rows, all_tabs=True):
        if not isinstance(rows, list) or len(rows) > MAX_TABS:
            raise ValueError("Invalid tabs.")
        drafts = {}
        for row in rows:
            key = row["id"]
            studio = self.get(key)
            doc = project(row.get("project") or studio.info)
            if bool(doc.get("sheet")) != bool(studio.info.get("sheet")):
                raise ValueError("Tab type changed. Reopen the tab.")
            drafts[key] = doc
        if active not in drafts:
            raise ValueError("Select a tab to save.")
        if not all_tabs:
            keys = {active}
            for edits in versions(drafts[active]):
                keys.update(references(edits))
            drafts = {k: v for k, v in drafts.items() if k in keys}
        for doc in drafts.values():
            for edits in versions(doc):
                for ref in references(edits):
                    if not doc.get("sheet") or ref not in drafts or drafts[ref].get("sheet"):
                        raise ValueError(
                            "A linked source is missing. Restore the tab before saving."
                        )
        if len(drafts) == 1 and not drafts[active].get("sheet"):
            studio = self.get(active)
            draft = drafts[active]
            running = studio.active
            original = running.document if running else studio.info
            image = None
            if all(
                draft.get(k) == original.get(k)
                for k in ("source", "entry", "arguments", "cwd", "edits")
            ):
                image = (
                    running.result["scene"]["image"] if running else self.saved_views.get(active)
                )
            return self._single(studio, draft, image)
        data = io.BytesIO()
        total = 0
        with ZipFile(data, "w", compression=ZIP_STORED) as z:
            meta = {"schema": BOOK, "active": active, "tabs": list(drafts)}
            z.writestr("workbook.json", json.dumps(meta).encode("utf8"))
            for key, doc in drafts.items():
                studio = self.get(key)
                part = self._single(studio, doc)
                with ZipFile(io.BytesIO(part)) as tab:
                    total += sum(item.file_size for item in tab.infolist())
                if total > MAX_BOOK:
                    raise ValueError("The combined inputs are too large. Save individual tabs.")
                z.writestr(f"tabs/{key}.zip", part)
                image = (
                    studio.active.result["scene"]["image"]
                    if studio.active
                    else self.saved_views.get(key)
                )
                if image and not doc.get("sheet"):
                    z.writestr(f"views/{key}.png", base64.b64decode(image.split(",", 1)[1]))
            if data.tell() > MAX_BOOK - 64 * 1024:
                raise ValueError("The project is too large. Save individual tabs.")
        return data.getvalue()

    def close(self):
        with self.lock:
            tabs = list(self.tabs.values())
            self.tabs.clear()
            self._pair_views.clear()
        for studio in tabs:
            studio.close()
