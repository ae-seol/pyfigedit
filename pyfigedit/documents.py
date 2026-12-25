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
import time
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

from .studio import Studio
from .process import Worker
from .workspace import MAX_BYTES, MAX_TEXT, Workspace, demo, load_json, project, read_member

BOOK = "pyfigedit/tabs/1"
MAX_TABS = 32
MAX_BOOK = MAX_BYTES + MAX_TEXT + 1024**2
TAB_ID = re.compile(r"[a-z0-9_-]{1,64}")


class BookRecords(dict):
    """Per-tab archives plus optional declarative split relationships."""

    def __init__(self):
        super().__init__()
        self.splits = {}


def _source_signature(doc):
    return hashlib.sha256(doc["source"].encode("utf8")).hexdigest()


def references(edits):
    return list(dict.fromkeys(p["sourceTab"] for p in edits.values() if p.get("kind") == "panel"))


def _panel_results(tasks, operation):
    """Use independent child renderers, preserving input and exception order."""
    if len(tasks) < 2:
        return list(map(operation, tasks))
    # Limit simultaneous image buffers even for a page with dozens of tabs.
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="pyfigedit-panel") as pool:
        return list(pool.map(operation, tasks))


def versions(doc):
    yield doc["edits"]
    for checkpoint in doc.get("checkpoints", ()):
        yield checkpoint["edits"]
    for stack in doc.get("history", {}).values():
        for row in stack:
            yield row["edits"]


def _valid_piece(row):
    """Check geometry used by merge before registering any reopened split tabs."""
    def numeric(values, length):
        return isinstance(values, list) and len(values) == length and all(
            type(value) in (int, float) and -1e9 < value < 1e9 for value in values
        )

    if not isinstance(row, dict) or not numeric(row.get("bounds"), 4):
        return False
    if min(row["bounds"][2:]) <= 0:
        return False
    if not all(isinstance(row.get(k), dict) for k in ("aliases", "layout", "boxes", "labels")):
        return False
    aliases = row["aliases"]
    symbols = row.get("symbols", {})
    return (
        all(isinstance(value, str) for value in aliases.values())
        and len(set(aliases.values())) == len(aliases)
        and isinstance(row["layout"].get("edits"), dict)
        and all(key in aliases and numeric(box, 4) for key, box in row["boxes"].items())
        and isinstance(symbols, dict)
        and all(key in aliases and numeric(center, 2) for key, center in symbols.items())
    )


def unpack_book(raw, *, background=False):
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
        result = BookRecords()
        total = 0
        for key in tabs:
            part = z.read(f"tabs/{key}.zip")
            with ZipFile(io.BytesIO(part)) as child:
                total += sum(i.file_size for i in child.infolist())
            if total > MAX_BOOK:
                raise ValueError("Expanded project exceeds 525 MiB.")
            doc, files, meta = Workspace.unpack_project(part, background=background)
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
        layouts = book.get("axisSplits", {})
        if not isinstance(layouts, dict) or len(layouts) > MAX_TABS:
            raise ValueError("Invalid split layouts.")
        claimed = set()
        for page, split in layouts.items():
            if (
                not isinstance(split, dict)
                or page not in result
                or not result[page][0].get("sheet")
            ):
                raise ValueError("Invalid split page.")
            origin, sources = split.get("origin"), split.get("sources")
            for field in ("mergedFields", "mergedMetadata"):
                previous = split.get(field, {})
                if not isinstance(previous, dict) or any(
                    not isinstance(pair, list) or len(pair) != 2
                    or not all(isinstance(fields, dict) for fields in pair)
                    for pair in previous.values()
                ):
                    raise ValueError("Invalid split merge history.")
            if (
                not isinstance(origin, str)
                or not isinstance(sources, list)
                or not sources
                or not all(
                    isinstance(k, str) and k in result and not result[k][0].get("sheet")
                    for k in [origin, *sources]
                )
                or len({origin, *sources}) != len(sources) + 1
                or claimed.intersection([origin, *sources])
                or not isinstance(split.get("pieces"), list)
                or len(sources) != len(split["pieces"])
                or not all(_valid_piece(row) for row in split["pieces"])
            ):
                raise ValueError("Invalid split sources.")
            claimed.update([origin, *sources])
            result.splits[page] = split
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


def result_input(raw, *, background=False):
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
        data = read_member(z, raw, "results.sqlite", background=background)
        return doc, {"results.sqlite": data}, {}


class Documents:
    def __init__(self, root):
        self.lock = threading.RLock()
        self._reserve_lock = threading.Lock()
        self._reserve = None
        self.root = root
        self.primary = root
        self.tabs = {}
        self.splits = {}
        self.folded = {}
        self._pending_merges = {}
        self.saved_views = {}
        self._thumbs = {}
        self._pair_views = {}
        self._arrivals = []
        self._collected = None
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

    def prime_renderer(self, key):
        """Overlap importing Matplotlib with the browser's source review.

        At most one idle interpreter per window. It is never sent source,
        project paths, data or commands until Studio.run takes ownership.
        """
        with self.lock:
            studio = self.tabs.get(key)
        if studio is None:
            return
        with studio._lock, self._reserve_lock:
            if (self._reserve or studio.closed or studio.active or studio._candidate
                    or not studio.info.get("source") or studio.info.get("sheet")):
                return
            try:
                worker = Worker(studio.workspace.root, studio.timeout, rendering=True)
            except OSError:
                return  # Run can still create a fresh interpreter normally.
            timer = threading.Timer(20, self._expire_renderer, args=(worker,))
            timer.daemon = True
            self._reserve = studio, worker, timer
            timer.start()

    def _expire_renderer(self, worker):
        with self._reserve_lock:
            if not self._reserve or self._reserve[1] is not worker:
                return
            self._reserve = None
        worker.close()

    def take_renderer(self, studio):
        with self._reserve_lock:
            if not self._reserve or self._reserve[0] is not studio:
                return None
            _, worker, timer = self._reserve
            self._reserve = None
            timer.cancel()
        if worker._process.poll() is not None:
            worker.close()
            return None
        return worker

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
            by_page = {
                page: {"splitOrigin": plan["origin"], "splitSources": plan["sources"]}
                for page, plan in self.splits.items()
                if page in self.tabs
            }
            restored = {self.splits[key]["origin"]: key for key in self.folded}
            return [
                {
                    "id": k,
                    "name": s.info["name"],
                    "ready": bool(s.active),
                    "lazyPanel": bool(s.split_check and s.auto),
                    "sheet": bool(s.info.get("sheet")),
                    "transfer": getattr(s, "transfer_example", False),
                    "thumb": self.thumbnail(k, s),
                    **({"checkpointSources": list(dict.fromkeys(
                        source for pin in s.info["checkpoints"] for source in references(pin["edits"])
                    ))} if s.info.get("sheet") and s.info.get("checkpoints") else {}),
                    **by_page.get(k, {}),
                    **({"redoSplit": restored[k]} if k in restored else {}),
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

    def add(self, request):
        """Open a local plot for the desktop connector. The page shows it on its next check.

        Nothing runs here. Trusted Python starts when the page opens the tab and
        everything else waits for Run, as in a new editor.
        """
        from .app import _prepare_studio
        from .workspace import DEMOS

        source, example = request.get("source"), request.get("demo")
        if bool(source) == bool(example):
            raise ValueError("Choose a plot or an example.")
        if example and example not in DEMOS:
            raise ValueError("Unknown example.")
        if source and not (isinstance(source, str) and Path(source).is_absolute()):
            raise ValueError("Use an absolute path.")
        files = request.get("files") or []
        studio, _ = _prepare_studio(
            source or None, files=files or None, entry=request.get("entry") or "",
            timeout=self.root.timeout, example=example or "spectrum",
            auto=bool(example) or request.get("trusted") is True,
        )
        try:
            studio.starter = False
            with self.lock:
                before = set(self.tabs)
                if studio.pending_tabs:
                    if files:
                        raise ValueError("Open the tabbed project first, then add data to its tabs.")
                    key = self._import(*studio.pending_tabs)
                else:
                    if len(self.tabs) >= MAX_TABS:
                        raise ValueError("Close a tab before opening another.")
                    key = _tab_id()
                    self._register(key, studio)
                    if studio.pending_view:
                        self.saved_views[key] = studio.pending_view
                        studio.pending_view = None
                self._arrivals.append((key, [k for k in self.tabs if k not in before]))
                target = self.tabs[key]
                # Browsers slow timers in a hidden page to one per minute.
                connected = self._collected is not None and time.monotonic() - self._collected < 75
                result = {
                    "tab": key,
                    "name": target.info["name"],
                    "tabs": [s.info["name"] for s in self.tabs.values()],
                    "review": not target.auto,
                    "connected": connected,
                    # A page that was never opened collects the tab from the first link.
                    "reopen": self._collected is not None and not connected,
                }
        except BaseException:
            studio.close()
            raise
        if target is not studio:
            studio.close()
        return result

    def visited(self):
        self._collected = time.monotonic()

    def collect(self):
        """Hand each added plot to the page once."""
        with self.lock:
            self.visited()
            if not self._arrivals:
                return []
            batch, self._arrivals = self._arrivals, []
            rows = {row["id"]: row for row in self.info()}
            return [
                {"tab": key, "rows": [rows[k] for k in keys if k in rows]}
                for key, keys in batch
                if key in rows
            ]

    def split_axes(self, studio, session, plan):
        """Register generated pairs only after every selected axis has been captured."""
        groups = plan.get("groups") if isinstance(plan, dict) else None
        if not isinstance(groups, list) or not groups:
            raise ValueError("Choose at least one axes group.")
        if len(self.tabs) + len(groups) + 1 > MAX_TABS:
            raise ValueError(
                f"Choose up to {max(0, MAX_TABS - len(self.tabs) - 1)} groups or close some tabs."
            )

        def keys(value):
            return isinstance(value, list) and all(isinstance(k, str) for k in value)

        if (
            not keys(plan.get("pageTexts", []))
            or not keys(plan.get("detached", []))
            or not keys(plan.get("excludedLayers", []))
            or not all(
                isinstance(g, dict)
                and keys(g.get("ids"))
                and keys(g.get("layers", []))
                and (g["ids"] or g.get("layers"))
                and keys(g.get("texts", []))
                and keys(g.get("scales", []))
                and isinstance(g.get("name", ""), str)
                for g in groups
            )
        ):
            raise ValueError("Invalid axes grouping.")
        ids = [k for group in groups for k in group["ids"]]
        if len(set(ids)) != len(ids):
            raise ValueError("Each axis can belong to one output.")
        layers = [key for g in groups for key in g.get("layers", [])]
        if len(layers) != len(set(layers)):
            raise ValueError("Each object can belong to one tab.")
        if set(layers).intersection(plan.get("excludedLayers", [])):
            raise ValueError("An excluded layer cannot also be assigned to a tab.")
        plan = {
            "routeBars": plan.get("routeBars") is True,
            "detached": plan.get("detached", []),
            "excludedLayers": plan.get("excludedLayers", []),
            "linked": plan.get("linked") is True,
            "groups": [
                {
                    "ids": g["ids"],
                    "name": g.get("name", ""),
                    "texts": g.get("texts", []),
                    "scales": g.get("scales", []),
                    "layers": g.get("layers", []),
                }
                for g in groups
            ],
            "pageTexts": plan.get("pageTexts", []),
        }
        with studio._lock:
            active = studio._check(session)
            revision = studio.revision
            if active.document.get("sheet"):
                raise ValueError("Select a source figure first.")
            if not layers and sum(
                n["kind"] == "axes" and n["parent"] == "fig" for n in active.result["scene"]["nodes"]
            ) < 2:
                raise ValueError("Split requires two or more main axes.")
            if any(
                k in self.tabs and studio.tab_id in [s["origin"], *s["sources"]]
                for k, s in self.splits.items()
            ):
                raise ValueError("This figure is already split. Merge it first.")
            raw = active.worker.call(
                "split_axes",
                plan=plan,
                doc={k: active.document[k] for k in ("groups", "names", "locked", "edits")},
            )
        records = {}
        checks = {}
        with ZipFile(io.BytesIO(raw)) as z:
            data = json.loads(z.read("info.json"))
            for i, row in enumerate(data["groups"]):
                key = f"axis_{i}"
                doc, files, meta = result_input(z.read(f"{i}.zip"))
                doc.update(row["layout"], name=row["name"])
                image = None
                if f"{i}.png" in z.namelist():
                    image = "data:image/png;base64," + base64.b64encode(z.read(f"{i}.png")).decode(
                        "ascii"
                    )
                records[key] = doc, files, meta, image
                checks[key] = {"digest": row["digest"], "native3D": row["native3D"]}
                if plan["linked"]:
                    x, y, w, h = row["bounds"]
                    size = data["page"]["fig"]
                    data["page"][f"new:split-panel-{i}"] = {
                        "kind": "panel",
                        "sourceTab": key,
                        "panelName": row["name"],
                        "ratio": w * size["width"] / (h * size["height"]),
                        "x": x,
                        "y": y,
                        "w": w,
                        "h": h,
                        "visible": True,
                        "zorder": (1 if plan["groups"][i]["ids"] else 2) + i * 0.01,
                    }
        records["page"] = (
            project({"sheet": True, "name": "Axes layout", "edits": data["page"]}),
            {},
            {},
            None,
        )
        with self.lock:
            if (self.tabs.get(studio.tab_id) is not studio or studio.active is not active
                    or studio.revision != revision or any(
                        key in self.tabs and studio.tab_id in [p["origin"], *p["sources"]]
                        for key, p in self.splits.items()
                    )):
                raise ValueError("The source changed while splitting. Review it and try again.")
            before = set(self.tabs)
            page = self._import("page", records, split_checks=checks)
            # A new split replaces this figure's redo branch, including any
            # disposable workers and previews retained for instant restore.
            retired = []
            for key in list(self.folded):
                if self.splits[key]["origin"] == studio.tab_id:
                    self.splits.pop(key)
                    self._pending_merges.pop(key, None)
                    for tab, old in self.folded.pop(key).items():
                        retired.append(tab)
                        self.saved_views.pop(tab, None)
                        self._thumbs.pop(tab, None)
                        old.close()
            sources = [key for key in self.tabs if key not in before and key != page]
            self.splits[page] = {
                "origin": studio.tab_id,
                "sources": sources,
                # A source or page can mutate its draft in place. Keep independent
                # baselines so merge can still see title, group and style changes.
                "pieces": deepcopy(data["groups"]),
                "linked": plan["linked"],
                "pageEdits": deepcopy(data["page"]),
                "labels": data["labels"],
                "sourceHashes": [
                    _source_signature(self.tabs[k].info) for k in [studio.tab_id, *sources]
                ],
                "labelOffsets": {
                    k: [p.get("dx", 0), p.get("dy", 0)]
                    for k, p in active.document["edits"].items()
                    if "dx" in p or "dy" in p
                },
            }
            state = self.state(page)
            state["retiredTabs"] = retired
            state["sourceTabs"] = sources
            return state

    def split_action(self, page, action):
        """Close or restore only the views created by one split. Never run tab code here."""
        from .split_axes import merge_changes, merge_layout, merge_metadata, merge_origin

        with self.lock:
            if not isinstance(page, str) or page not in self.splits:
                raise ValueError("The split is no longer available.")
            plan = self.splits[page]
            origin, sources = plan["origin"], plan["sources"]
            items = [*sources, page]
            if action == "redo":
                if page not in self.folded or origin not in self.tabs:
                    raise ValueError("There is no split to restore.")
                if len(self.tabs) + len(items) > MAX_TABS:
                    raise ValueError("Close some tabs before restoring this layout.")
                self.tabs.update(self.folded.pop(page))
            else:
                if not all(key in self.tabs for key in [origin, *items]):
                    raise ValueError("A split tab has been closed.")
                for key, studio in self.tabs.items():
                    if key not in items and set(references(studio.info["edits"])).intersection(
                        items
                    ):
                        raise ValueError(
                            "Another page still uses these tabs. Remove those links first."
                        )
                if any(
                    other["origin"] in items and k in self.tabs
                    for k, other in self.splits.items()
                    if k != page
                ):
                    raise ValueError("Rejoin the nested split first.")
                if action == "merge":
                    self._pending_merges.pop(page, None)
                    if plan.get("sourceHashes") != [
                        _source_signature(self.tabs[k].info) for k in [origin, *sources]
                    ]:
                        raise ValueError(
                            "Source code has changed. Keep the tabs and use Function + DB to combine that code."
                        )
                    base = merge_origin(
                        self.tabs[origin].info, plan.get("mergedFields"), plan.get("mergedMetadata")
                    )
                    fields = merge_layout(
                        base,
                        self.tabs[page].info,
                        {k: self.tabs[k].info for k in sources},
                        plan,
                    )
                    checked = project({**self.tabs[origin].info, **fields})
                    self._pending_merges[page] = (
                        {k: checked[k] for k in fields},
                        merge_changes(base["edits"], checked["edits"]),
                        merge_changes(merge_metadata(base), merge_metadata(checked)),
                    )
                    return {"layout": {k: checked[k] for k in fields}, "origin": origin}
                if action != "fold":
                    raise ValueError("Choose a split operation.")
                # Only a completed render followed by a fold advances the baseline.
                pending = self._pending_merges.pop(page, None)
                if pending is not None and all(
                    self.tabs[origin].info[key] == value for key, value in pending[0].items()
                ):
                    plan["mergedFields"] = pending[1]
                    plan["mergedMetadata"] = pending[2]
                self.folded[page] = {k: self.tabs.pop(k) for k in items}
            return {"tab": origin, "page": page, "sourceTabs": sources, "tabs": self.info()}

    def _import(self, active, records, root=None, *, split_checks=None):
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
                    if split_checks and key in split_checks:
                        child = created[mapping[key]]
                        child.split_check = split_checks[key]
                        child.auto = True
            except Exception:
                for studio in created.values():
                    studio.close()
                raise
            for key, studio in created.items():
                self._register(key, studio)
            for old, plan in getattr(records, "splits", {}).items():
                self.splits[mapping[old]] = {
                    **plan,
                    "origin": mapping[plan["origin"]],
                    "sources": [mapping[k] for k in plan["sources"]],
                }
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
        pair = result_input(raw, background=True)
        if pair:
            with self.lock:
                view = (
                    self._pair_views.get(hashlib.sha256(raw).digest()) if self._pair_views else None
                )
            key = self._import("plot", {"plot": (*pair, view)})
            return self.state(key)
        book = unpack_book(raw, background=True)
        if book is None:
            book = ("plot", {"plot": Workspace.unpack_project(raw, include_preview=True, background=True)})
        key = self._import(*book)
        return self.state(key)

    def close_all(self, expected):
        """Check the requested tab set before replacing it with an empty workspace."""
        with self.lock:
            if expected != list(self.tabs):
                raise ValueError("The open tabs changed. Review them before closing.")
            blank = Studio({"name": "Untitled"}, timeout=self.root.timeout, auto=False)
            old = list(self.tabs.values())
            old.extend(t for batch in self.folded.values() for t in batch.values())
            self.tabs.clear()
            self.splits.clear()
            self.folded.clear()
            self._pending_merges.clear()
            self.saved_views.clear()
            self._thumbs.clear()
            self._pair_views.clear()
            self.primary = self.root = blank
            key = _tab_id()
            self._register(key, blank)
        for studio in old:
            studio.close()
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
            for page, plan in list(self.splits.items()):
                if key in [page, plan["origin"], *plan["sources"]]:
                    self.splits.pop(page)
                    self._pending_merges.pop(page, None)
                    for hidden in self.folded.pop(page, {}).values():
                        hidden.close()
                        self.saved_views.pop(hidden.tab_id, None)
                        self._thumbs.pop(hidden.tab_id, None)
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

    def detail_tiles(self, active, box, width, ids=None):
        """Re-render only the visible parts of live, undersampled source panels."""
        by_source = {}
        x, y, w, h = box
        for key, p in active.document["edits"].items():
            if p.get("kind") != "panel" or not p.get("visible", True):
                continue
            if ids is not None and key not in ids and "fig" not in ids:
                continue
            source = self.get(p["sourceTab"])
            child = source.active
            if not child:
                continue
            target = int(min(24000, width * p["w"]))
            if target <= child.result["scene"]["width"]:
                continue
            left = max(0, (x - p["x"]) / p["w"])
            top = max(0, (y - p["y"]) / p["h"])
            right = min(1, (x + w - p["x"]) / p["w"])
            bottom = min(1, (y + h - p["y"]) / p["h"])
            if min(right - left, bottom - top) * target < 3:
                continue
            area = [left, top, right - left, bottom - top]
            by_source.setdefault(p["sourceTab"], []).append((key, child, area, target))

        def render_tile(task):
            key, child, area, target = task
            raw = child.worker.call("detail", box=area, width=target, optional_detail=ids is None)
            if raw is None:
                return key, None
            return key, {
                "box": area,
                "image": "data:image/png;base64," + base64.b64encode(raw).decode("ascii"),
            }
        # Repeated placements share one interpreter. Queue them together so
        # an optional tile never cancels or skips a sibling on the same page.
        def render_source(batch):
            return list(map(render_tile, batch))

        batches = _panel_results(list(by_source.values()), render_source)
        tiles = {key: tile for batch in batches for key, tile in batch}
        return tiles if all(tiles.values()) else None

    def print_page(self, active, options):
        # A private child-to-child transfer preserves native artists for PDF and SVG.
        # Only worker output is used. Neither archive data nor HTTP-supplied paths
        # are ever used as serialized Python input.
        with tempfile.TemporaryDirectory(prefix="pfe-print-") as directory:
            def render_frame(task):
                key, studio, item = task
                with studio._lock:
                    studio._check(item.token)
                    payload = item.worker.call("panel_frame", edits=item.document["edits"])
                path = Path(directory) / f"{key}.frame"
                path.write_bytes(payload)
                return key, str(path)

            tasks = list(self._running(active.document["edits"]))
            frames = dict(_panel_results(tasks, render_frame))
            return active.worker.call(
                "export", edits=active.document["edits"], frames=frames, **options
            )

    def capture_page(self, active):
        from .page_export import combine

        doc = active.document
        def capture_part(task):
            key, studio, source = task
            with studio._lock:
                return key, (studio.info["name"], studio.capture(source.token))

        parts = dict(_panel_results(list(self._running(doc["edits"])), capture_part))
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
            splits = {
                page: p
                for page, p in self.splits.items()
                if all(k in drafts for k in [page, p["origin"], *p["sources"]])
            }
            if splits:
                meta["axisSplits"] = splits
                if len(json.dumps(meta).encode("utf8")) > MAX_TEXT:
                    raise ValueError(
                        "This layout is too large. Save the page and its linked tabs separately."
                    )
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
            tabs.extend(item for batch in self.folded.values() for item in batch.values())
            self.folded.clear()
            self.splits.clear()
            self._pending_merges.clear()
            self.tabs.clear()
            self._pair_views.clear()
        for studio in tabs:
            studio.close()
