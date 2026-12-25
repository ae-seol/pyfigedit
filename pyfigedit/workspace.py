"""Ephemeral input files, portable project format, and demo inputs."""

from __future__ import annotations

import base64
import copy
import io
import json
import keyword
import math
import ntpath
import os
import re
import shutil
import tempfile
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PureWindowsPath

from .presentation import clean_edits

SCHEMA = "pyfigedit/1"
LAYOUT_SCHEMA = "pyfigedit-layout/1"
LAYOUT_FIELDS = (
    "edits",
    "groups",
    "names",
    "locked",
    "preset",
    "palette",
    "customColors",
    "anchors",
)
DEMO_DIR = Path(__file__).parent / "demos"
DEMOS = {
    "spectrum": ("Sample 01", "Spectra", "Three curves and a field map"),
    "publication": ("Sample 02", "Inset", "Peak detail and scale bar"),
    "comparison": ("Sample 03", "Two maps", "Shared color scale"),
    "panels": ("Sample 04", "Two runs", "Voltage and current by condition"),
    "measurements": ("Sample 05", "Traces", "Sensor signals with error bands"),
    "kinetics": ("Sample 06", "Kinetics", "Markers and a time annotation"),
    "points": ("Sample 07", "Scatter", "Weighted points and colorbar"),
    "grid": ("Sample 08", "Grid", "2 × 2 curves and grouped bars"),
    "lorenz": ("Sample 09", "Lorenz attractor", "Dynamics · 3D trajectory"),
    "wave": ("Sample 10", "Wave interference", "Physics · 3D surface"),
    "penguins": ("Sample 11", "Palmer penguins", "Ecology · 3D scatter"),
    "airfoil": ("Sample 12", "Airfoil noise", "Acoustics · log frequency"),
    "wine": ("Sample 13", "Wine chemistry", "Food science · correlation map"),
    "ising": ("Sample 14", "Ising phase transition", "Statistical physics · exact and simulated"),
    "domains": ("Sample 15", "Spin domains", "Statistical physics · lattice snapshots"),
    "rheology": ("Sample 16", "Dense suspensions", "Soft matter · friction and packing"),
    "fluctuations": ("Sample 17", "Pressure fluctuations", "Soft matter · normalized time series"),
    "strain": ("Sample 18", "LIGO spectra", "Astrophysics · detector strain"),
    "seismicity": ("Sample 19", "Global seismicity", "Earth science · magnitude and depth"),
    "cities": ("Sample 20", "Urban population", "Demography · four countries"),
    "contours": ("Sample 21", "3D contours", "Level curves and a filled projection"),
    "trefoil": ("Sample 22", "Trefoil knot", "3D geometry · closed tube"),
    "orbital": ("Sample 23", "Hydrogen orbital", "3D volume · density isosurface"),
    "hull": ("Sample 24", "Moment curve and hull", "3D solid · Cubic curve and sections"),
}
PAGE_SOURCE = """def make_figure():
    import matplotlib.pyplot as plt
    return plt.figure(figsize=(180/25.4, 120/25.4), layout='none')
"""

MAX_BYTES = 512 * 1024**2
MAX_TEXT = 12 * 1024**2
MAX_FILES = 128
_EXTRACTORS = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pyfigedit-input")
_BACKGROUND_SIZE = 2 * 1024**2


class PackedInput:
    """A validated ZIP member. Only raw file bytes are processed off the UI path."""

    def __init__(self, raw, entry):
        self.raw = raw
        self.entry = entry

    def __len__(self):
        return self.entry.file_size

    def unpack(self, dest):
        # No user path is extracted. The workspace owns dest and checks the file
        # count and total uncompressed size before scheduling this operation.
        with zipfile.ZipFile(io.BytesIO(self.raw)) as archive:
            with archive.open(self.entry) as source, dest.open("wb") as output:
                shutil.copyfileobj(source, output, 1024**2)
                if output.tell() != len(self):
                    raise ValueError("Incomplete ZIP input.")


def read_member(archive, raw, name, *, background):
    entry = archive.getinfo(name)
    if background and entry.file_size >= _BACKGROUND_SIZE and isinstance(raw, bytes):
        if entry.flag_bits & 1 or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            return archive.read(entry)
        # Reject a bad local header before creating the tab. Reading to EOF in
        # the worker also checks the CRC before Run, Save or data access.
        with archive.open(entry):
            pass
        return PackedInput(raw, entry)
    return archive.read(entry)
MODES = {"auto", "path", "array", "table", "json", "archive", "image"}


def safe_name(name: str) -> str:
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > 222
        or name.endswith((" ", "."))
        or name in (".", "..")
        or (
            ntpath.isreserved(name)
            if hasattr(ntpath, "isreserved")
            else PureWindowsPath(name).is_reserved()
        )
        or re.search(r'[\x00-\x1f<>:"/\\|?*]', name)
    ):
        raise ValueError("Use a file name without paths or reserved characters.")
    return name


def identifier(name: str) -> str:
    value = re.sub(r"\W+", "_", Path(name).stem, flags=re.UNICODE).strip("_")
    if not value:
        value = "data"
    if not value.isidentifier() or keyword.iskeyword(value):
        value = "data_" + value
    return value


def load_json(data) -> dict:
    if isinstance(data, bytes):
        data = data.decode("utf-8-sig")

    def invalid(value):
        raise ValueError(f"Invalid number {value}")

    def floating(value):
        number = float(value)
        return number if math.isfinite(number) else invalid(value)

    result = json.loads(data, parse_constant=invalid, parse_float=floating)
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object.")
    return result


def sanitize_edits(edits) -> dict:
    if not isinstance(edits, dict) or len(edits) > 25000:
        raise ValueError("Expected edits keyed by object ID.")
    for key, props in edits.items():
        if (
            not isinstance(key, str)
            or key in ("__proto__", "constructor", "prototype")
            or not isinstance(props, dict)
        ):
            raise ValueError("Invalid object ID or settings.")
        for prop, val in props.items():
            if (
                not isinstance(prop, str)
                or prop.startswith("__")
                or prop in ("constructor", "prototype")
            ):
                raise ValueError("Invalid edit property.")
            if not isinstance(val, (str, float, int, list, type(None))):
                raise ValueError(f"Unsupported value for {key} / {prop}")
            if isinstance(val, list) and not all(isinstance(x, (str, float, int)) for x in val):
                raise ValueError(f"Unsupported list for {key} / {prop}")
    return clean_edits(edits, for_storage=True)


def _project_preview(value, *, resize=False):
    """A static, size-limited view for opening a single plot without running Python."""
    from PIL import Image

    prefix = "data:image/png;base64,"
    if (
        not isinstance(value, str)
        or not value.startswith(prefix)
        or len(value) > (48 if resize else 2) * 1024**2
    ):
        return None
    try:
        raw = base64.b64decode(value[len(prefix) :], validate=True)
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
            if image.width * image.height > 12_000_000:
                return None
            if resize:
                image.thumbnail((1000, 820), Image.Resampling.LANCZOS)
                out = io.BytesIO()
                image.save(out, format="PNG", compress_level=4)
                value = prefix + base64.b64encode(out.getvalue()).decode("ascii")
            else:
                image.verify()
            if len(value) <= 2 * 1024**2:
                return value
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        pass
    return None


def _history_preview(value):
    """Ignore malformed, oversized or non-JPEG thumbnails in imported projects."""
    from PIL import Image

    prefix = "data:image/jpeg;base64,"
    if not isinstance(value, str) or len(value) > 24576 or not value.startswith(prefix):
        return None
    try:
        data = base64.b64decode(value[len(prefix) :], validate=True)
        with Image.open(io.BytesIO(data), formats=["JPEG"]) as image:
            if image.width <= 240 and image.height <= 144:
                image.verify()
                return value
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        pass
    return None


def _history_step(row):
    """Only presentation edits belong in history. Never include code, inputs or paths."""
    if not isinstance(row, dict):
        raise ValueError("Invalid history entry.")
    allowed = ("edits", "groups", "locked", "names", "preset", "palette", "customColors", "name")
    state = project({k: row[k] for k in allowed if k in row})
    return {"label": str(row.get("label", "Edit"))[:160], **{k: state[k] for k in allowed}}


def _checkpoints(rows):
    """Explicit checkpoints keep their own previews, outside both rolling limits."""
    if not isinstance(rows, list):
        raise ValueError("Invalid checkpoints.")
    result = []
    for row in rows:
        step = _history_step(row)
        preview = _history_preview(row.get("thumbnail"))
        if not preview:
            raise ValueError("Missing or invalid checkpoint preview.")
        if "anchors" in row:
            step["anchors"] = project({"anchors": row["anchors"]})["anchors"]
        result.append({**step, "thumbnail": preview})
    return result


def _history(raw):
    if not isinstance(raw, dict) or set(raw) - {"undo", "redo"}:
        raise ValueError("Invalid edit history.")
    items = {}
    remaining = 8
    for name in ("undo", "redo"):
        values = raw.get(name, [])
        if not isinstance(values, list) or len(values) > 100:
            raise ValueError("Invalid history length.")
        items[name] = []
        for row in values:
            items[name].append(_history_step(row))
            if remaining and row.get("thumbnail"):
                preview = _history_preview(row["thumbnail"])
                if preview:
                    items[name][-1]["thumbnail"] = preview
                    remaining -= 1
    return items


def project(raw: dict) -> dict:
    """Validate document structure. This never executes a project's Python."""
    if not isinstance(raw, dict) or raw.get("schema", SCHEMA) != SCHEMA:
        raise ValueError("Unsupported project version.")
    if raw.get("sheet") is True:
        raw = {
            **raw,
            "source": PAGE_SOURCE,
            "filename": "page.py",
            "cwd": "",
            "entry": "make_figure",
            "arguments": {},
        }
    source = raw.get("source", "")
    if not isinstance(source, str) or len(source.encode("utf-8")) > MAX_TEXT:
        raise ValueError("Python source must fit within 12 MiB.")
    args = raw.get("arguments", {})
    if not isinstance(args, dict):
        raise ValueError("Provide arguments as a JSON object.")
    groups = raw.get("groups", [])
    if not isinstance(groups, list) or len(groups) > 5000:
        raise ValueError("Invalid group list.")
    children = {}
    by_id = {}
    for g in groups:
        if (
            not isinstance(g, dict)
            or not isinstance(g.get("id"), str)
            or not g["id"].startswith("group:")
            or not isinstance(g.get("name"), str)
            or len(g["name"]) > 500
            or g["id"] in by_id
            or not isinstance(g.get("children"), list)
        ):
            raise ValueError("Invalid group.")
        by_id[g["id"]] = g
        for child in g["children"]:
            if not isinstance(child, str) or child in children:
                raise ValueError("An object belongs to multiple groups.")
            children[child] = g["id"]
    for gid in by_id:
        visited = set()
        while gid in children:
            if gid in visited or len(visited) > 100:
                raise ValueError("Group cycle or excessive nesting.")
            visited.add(gid)
            gid = children[gid]
    locked = raw.get("locked", [])
    if not isinstance(locked, list) or not all(isinstance(i, str) for i in locked):
        raise ValueError("Invalid lock state.")
    filename = safe_name(raw.get("filename") or "figure.py")
    entry = str(raw.get("entry") or "").strip()
    if entry and not entry.isidentifier():
        raise ValueError("Enter only the function name.")
    anchors = raw.get("anchors", {})
    names = raw.get("names", {})
    if not isinstance(anchors, dict) or not isinstance(names, dict):
        raise ValueError("Invalid object description.")
    colors = raw.get("customColors", [])
    if (
        not isinstance(colors, list)
        or len(colors) > 24
        or not all(isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in colors)
    ):
        raise ValueError("Use up to 24 #RRGGBB colors.")
    return {
        "schema": SCHEMA,
        **({"history": _history(raw["history"])} if "history" in raw else {}),
        **({"checkpoints": _checkpoints(raw["checkpoints"])} if "checkpoints" in raw else {}),
        **({"sheet": True} if raw.get("sheet") is True else {}),
        **(
            {
                "paper": {
                    k: str(raw["paper"][k])[:2500]
                    for k in ("journal", "columns", "caption", "number", "position")
                    if k in raw["paper"]
                }
            }
            if isinstance(raw.get("paper"), dict)
            else {}
        ),
        "name": str(raw.get("name") or "Untitled")[:180],
        "source": source,
        "filename": filename,
        "entry": entry,
        "arguments": args,
        "cwd": str(raw.get("cwd") or "").strip(),
        "edits": sanitize_edits(raw.get("edits", {})),
        "groups": [{k: g[k] for k in ("id", "name", "children")} for g in groups],
        "locked": locked,
        "anchors": {
            k: v
            for k, v in anchors.items()
            if isinstance(k, str)
            and isinstance(v, list)
            and len(v) in (2, 3, 5)
            and all(isinstance(i, str) for i in v)
        },
        "names": {
            k: v[:200]
            for k, v in names.items()
            if isinstance(k, str)
            and isinstance(v, str)
            and k not in {"__proto__", "constructor", "prototype"}
        },
        "preset": str(raw.get("preset") or "")[:120],
        "palette": str(raw.get("palette") or "")[:120],
        "customColors": colors,
    }


def layout_targets(doc):
    """The stable identities used by styles, locks, names and nested groups."""
    refs = set(doc["edits"]) | set(doc["locked"]) | set(doc["names"])
    refs.update(p["panel"] for p in doc["edits"].values() if isinstance(p.get("panel"), str))
    refs.update(p["legendSource"] for p in doc["edits"].values() if isinstance(p.get("legendSource"), str))
    for group in doc["groups"]:
        refs.update(group["children"])
    return sorted(k for k in refs if not k.startswith(("new:", "group:")))


def layout_only(doc):
    """Copy only presentation settings. Omit Python, paths, inputs and arguments."""
    fields = {k: copy.deepcopy(doc[k]) for k in LAYOUT_FIELDS}
    refs = set(layout_targets(doc))
    fields["anchors"] = {k: v for k, v in fields["anchors"].items() if k in refs}
    return {"schema": LAYOUT_SCHEMA, **fields}


def read_layout(value):
    if isinstance(value, (str, os.PathLike)):
        path = Path(value).expanduser()
        if path.stat().st_size > MAX_TEXT:
            raise ValueError("Layout is too large.")
        value = load_json(path.read_bytes())
    if (
        not isinstance(value, dict)
        or value.get("schema") not in (LAYOUT_SCHEMA, SCHEMA)
        or "edits" not in value
    ):
        raise ValueError("Choose a PyFigEdit layout file.")
    # A full project may be used as a layout. Its source, cwd, data files,
    # function name and arguments are ignored even when present.
    checked = project({k: value[k] for k in LAYOUT_FIELDS if k in value})
    return {k: checked[k] for k in LAYOUT_FIELDS}


def _example_layout(which):
    """A fully editable example. No data are encoded as decorative paths."""
    from .publication_demo import comparison_layout, publication_layout

    return comparison_layout() if which == "comparison" else publication_layout()


def demo(which: str) -> tuple[dict, dict]:
    if isinstance(which, str) and which.startswith("paper:"):
        from .author_cases import example

        return example(which)
    walkthrough = which in ("scriptlab", "scriptlab-edited")
    edited = which == "scriptlab-edited"
    if walkthrough:
        which = "scriptlab"
    if not walkthrough and which not in DEMOS:
        raise ValueError("Unknown example.")
    import inspect

    from . import load_results
    from .demo_results import database
    from .gallery import credited_source, walkthrough_layout

    source = (DEMO_DIR / f"{which}.py").read_text(encoding="utf-8")
    # Include the loader in the editable source so the function can travel alone.
    source = credited_source(which, source.replace("from pyfigedit import load_results\n\n", ""))
    source = source.rstrip() + "\n\n\n" + inspect.getsource(load_results)
    files = {"results.sqlite": database(which, DEMO_DIR)}
    return project(
        {
            "name": "Field sweep" if walkthrough else DEMOS[which][0],
            "filename": f"{which}.py",
            "arguments": {"run": "baseline"} if which == "panels" else {},
            "source": source,
            "entry": "make_figure",
            **(walkthrough_layout() if edited else {}),
            **(_example_layout(which) if which in ("publication", "comparison") else {}),
        }
    ), files


class Workspace:
    """A single editable staging area. Each run receives its own file copies."""

    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="pyfigedit-", ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name)
        self._lock = threading.RLock()
        self._entries = {}
        self._missing = {}
        self._pending = {}
        self.staging = self.root / "data"
        self.staging.mkdir()

    def close(self):
        with self._lock:
            self._finish(discard=True)
            self._tmp.cleanup()

    @staticmethod
    def _discard_jobs(jobs):
        for job in jobs.values():
            if not job.cancel():
                job.exception()  # wait for the writer before deleting its directory
        jobs.clear()

    def _finish(self, name=None, *, discard=False):
        """Synchronize before reading, replacing or removing any staged data."""
        if discard:
            if name is None:
                self._discard_jobs(self._pending)
            elif name in self._pending:
                self._discard_jobs({name: self._pending.pop(name)})
            return
        for key in list(self._pending) if name is None else [name]:
            job = self._pending.get(key)
            if job is None:
                continue
            try:
                job.result()
            except Exception as exc:
                # Leave the failed job in place so retries cannot use a partial file.
                raise ValueError(f"Cannot unpack {key}: {exc}") from exc
            del self._pending[key]

    def entries(self) -> list:
        with self._lock:
            return copy.deepcopy(list(self._entries.values()))

    def missing_names(self) -> list[str]:
        with self._lock:
            return list(self._missing)

    def stage(self, name: str, content: bytes, mode="auto", variable=""):
        name = safe_name(name)
        expected = self._missing.get(name)
        if expected and mode == "auto" and not variable:
            mode = expected.get("mode", "auto")
            variable = expected.get("variable", "")
        variable = variable or identifier(name)
        if (
            not isinstance(variable, str)
            or not variable.isidentifier()
            or keyword.iskeyword(variable)
        ):
            raise ValueError("Enter a valid Python variable name.")
        if mode not in MODES:
            raise ValueError("Unsupported data mode.")
        with self._lock:
            others = [v for n, v in self._entries.items() if name != n]
            if (
                len(others) >= MAX_FILES
                or len(content) + sum(v["size"] for v in others) > MAX_BYTES
            ):
                raise ValueError("Staged files are limited to 128 files and 512 MiB total.")
            if any(v["name"].casefold() == name.casefold() for v in others):
                raise ValueError("A file with different capitalization already exists.")
            if mode != "path" and any(
                v["variable"] == variable and v["mode"] != "path" for v in others
            ):
                raise ValueError(f"Duplicate variable name. {variable}")
            dest = self.staging / name
            if isinstance(content, PackedInput):
                self._finish(name, discard=True)
                self._pending[name] = _EXTRACTORS.submit(content.unpack, dest)
            else:
                tmp = self.root / "upload.part"
                tmp.write_bytes(content)
                self._finish(name, discard=True)
                os.replace(tmp, dest)
            self._entries[name] = dict(name=name, size=len(content), mode=mode, variable=variable)
            self._missing.pop(name, None)

    def configure(self, name, mode, variable):
        with self._lock:
            name = safe_name(name)
            if name not in self._entries:
                raise ValueError("File not found.")
            self._finish(name)
            self.stage(name, (self.staging / name).read_bytes(), mode, variable)

    def discard(self, name):
        with self._lock:
            name = safe_name(name)
            if name in self._entries:
                self._finish(name, discard=True)
                (self.staging / name).unlink(missing_ok=True)
                del self._entries[name]

    def get_file(self, name):
        with self._lock:
            if safe_name(name) not in self._entries:
                raise ValueError("Staged file missing.")
            self._finish(name)
            return (self.staging / name).read_bytes()

    def replace(self, files, metadata=None):
        """Replace the staging set atomically, without changing an active run."""
        metadata = metadata or {}
        with self._lock:
            previous, items, missing = self.staging, self._entries, self._missing
            candidate = Path(tempfile.mkdtemp(dir=self.root, prefix="data-"))
            pending, self._pending = self._pending, {}
            self.staging, self._entries, self._missing = candidate, {}, {}
            try:
                for name, content in files.items():
                    info = metadata.get(name, {})
                    self.stage(name, content, info.get("mode", "auto"), info.get("variable", ""))
            except Exception:
                self._finish(discard=True)
                self._pending = pending
                self.staging, self._entries, self._missing = previous, items, missing
                self._drop(candidate)
                raise
            self._discard_jobs(pending)
            self._drop(previous)
            self._missing = {
                name: dict(info) for name, info in metadata.items() if name not in files
            }

    def snapshot(self):
        with self._lock:
            self._finish()
            directory = Path(tempfile.mkdtemp(dir=self.root, prefix="run-"))
            try:
                for name in self._entries:
                    shutil.copyfile(self.staging / name, directory / name)
            except Exception:
                self._drop(directory)
                raise
            return directory, self.entries()

    def _drop(self, directory):
        directory = Path(directory).resolve()
        if directory.parent != self.root.resolve() or not directory.name.startswith(
            ("data", "run-")
        ):
            raise ValueError("Path outside working directory.")
        shutil.rmtree(directory, ignore_errors=True)

    def archive(self, obj, include_files=False, *, preview=None):
        """Return a UTF-8 project or a ZIP with a flat, opt-in data directory."""
        with self._lock:
            valid = project(obj)
            valid["files"] = self.entries() + list(self._missing.values())
            # Dense undo steps can spend several MiB on indentation alone.
            # Use the same JSON schema without dropping any history or pins.
            compact = bool(valid.get("history") or valid.get("checkpoints"))
            fmt = {"separators": (",", ":")} if compact else {"indent": 2}
            meta = json.dumps(valid, ensure_ascii=False, allow_nan=False, **fmt).encode("utf-8")
            if len(meta) > MAX_TEXT:
                raise ValueError("Project exceeds 12 MiB. Store arrays in separate files.")
            if not include_files:
                return meta
            self._finish()
            image = _project_preview(preview, resize=True)
            if image and len(meta) + len(image) + 64 <= MAX_TEXT:
                meta = json.dumps(
                    {**valid, "preview": image}, ensure_ascii=False, allow_nan=False, **fmt
                ).encode("utf8")
            with io.BytesIO() as b:
                with zipfile.ZipFile(
                    b, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2
                ) as z:
                    z.writestr("project.json", meta)
                    for name in self._entries:
                        z.write(self.staging / name, "data/" + name)
                return b.getvalue()

    def import_project(self, raw):
        """Stage a project. Do not execute code or extract caller-provided paths."""
        valid, files, metadata = self.unpack_project(raw)
        self.replace(files, metadata)
        return valid, self.missing_names()

    @staticmethod
    def unpack_project(raw, *, include_preview=False, background=False):
        """Parse project bytes for both browser and command-line entry points."""
        has_archive = raw.startswith(b"PK")
        files = {}
        if has_archive:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                infos = z.infolist()
                if (
                    len(infos) > MAX_FILES + 1
                    or sum(info.file_size for info in infos) > MAX_BYTES + MAX_TEXT
                ):
                    raise ValueError("Project file too large.")
                if len(set(z.namelist())) != len(infos):
                    raise ValueError("Duplicate archive entries.")
                if (
                    "project.json" not in z.namelist()
                    or z.getinfo("project.json").file_size > MAX_TEXT
                ):
                    raise ValueError("Missing or oversized project settings.")
                payload = raw
                raw = z.read("project.json")
                for info in infos:
                    if info.filename == "project.json":
                        continue
                    if not info.filename.startswith("data/"):
                        raise ValueError("Unknown project entries.")
                    name = safe_name(info.filename[5:])
                    files[name] = read_member(z, payload, info.filename, background=background)
        if len(raw) > MAX_TEXT:
            raise ValueError("Project settings too large.")
        doc = load_json(raw)
        if doc.get("schema") != SCHEMA:
            raise ValueError("Invalid PyFigEdit project.")
        valid = project(doc)
        entries = doc.get("files", [])
        if not isinstance(entries, list) or len(entries) > MAX_FILES:
            raise ValueError("Invalid input list.")
        metadata = {}
        seen = set()
        for item in entries:
            if not isinstance(item, dict):
                raise ValueError("Invalid file metadata.")
            name = safe_name(item.get("name"))
            if name.casefold() in seen:
                raise ValueError("Duplicate file names in project.")
            seen.add(name.casefold())
            mode = item.get("mode", "auto")
            variable = item.get("variable") or identifier(name)
            size = item.get("size", 0)
            if (
                not isinstance(mode, str)
                or mode not in MODES
                or not isinstance(variable, str)
                or not variable.isidentifier()
                or keyword.iskeyword(variable)
                or type(size) is not int
                or not 0 <= size <= MAX_BYTES
            ):
                raise ValueError("Invalid file settings.")
            metadata[name] = dict(name=name, size=size, mode=mode, variable=variable)
        result = valid, files, metadata
        return (*result, _project_preview(doc.get("preview"))) if include_preview else result
