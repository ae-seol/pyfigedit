"""Export independent, replay-checked notebook cells from the last committed figure."""

from __future__ import annotations

import ast
import json
import sqlite3
import tempfile
from contextlib import closing, nullcontext
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from .workspace import MAX_BYTES, MAX_TEXT


def panel_plan(fig):
    """Keep twin axes, insets and scales with their plot. Never split a live tab."""
    from .artists import _index_records
    from .integrity import native_views

    records = _index_records(fig)
    groups, axes = [], {}
    cameras = iter(native_views(fig))
    for key, kind, ax, parent, _ in records:
        if kind != "axes" or parent != "fig":
            continue
        siblings = ax._twinned_axes.get_siblings(ax)
        group = next((axes[a] for a in siblings if a in axes), None)
        if group is None:
            group = {"ids": [], "texts": [], "scales": [], "views": [], "name": ""}
            groups.append(group)
        axes[ax] = group
        group["ids"].append(key)
        if ax.name == "3d":
            group["views"].append(next(cameras))
    if len(groups) <= 1:
        return None

    def nearest(box):
        x, y = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2

        def distance(a):
            b = a.bbox
            return max(b.x0 - x, x - b.x1, 0) ** 2 + max(b.y0 - y, y - b.y1, 0) ** 2

        return axes[min(axes, key=distance)]

    for key, kind, obj, parent, _ in records:
        if parent != "fig":
            continue
        if kind == "colorbar":
            owner = getattr(obj.mappable, "axes", None)
            group = axes.get(owner) or nearest(obj.ax.bbox)
            group["scales"].append(key)
        elif kind in ("text", "note") and obj.get_visible() and obj.get_text():
            nearest(obj.get_window_extent(fig.canvas.get_renderer()))["texts"].append(key)
    return {"groups": groups, "pageTexts": [], "routeBars": True}


def _parts(studio, session, *, linked=False):
    from .transport import transfer_contract

    with studio._lock:
        active = studio._check(session)
        doc = active.document
        scene = active.result["scene"]
        if doc.get("sheet"):
            sources = list(studio.documents._running(doc["edits"]))
            if not sources:
                raise ValueError("Place a source figure on the page before exporting a notebook.")
            return [
                part for _, child, run in sources for part in _parts(child, run.token, linked=True)
            ]
        if sum(n["kind"] == "axes" and n["parent"] == "fig" for n in scene["nodes"]) > 1:
            raw = active.worker.call(
                "notebook_panels", doc={k: doc[k] for k in ("groups", "names", "locked", "edits")}
            )
            # A pair of twinned axes is still a single plot. The worker returns
            # its normal status dictionary in that case, not a panel archive.
            if isinstance(raw, bytes):
                with ZipFile(BytesIO(raw)) as archive:
                    groups = json.loads(archive.read("info.json"))["groups"]
                    return [(archive.read(f"{i}.zip"), check) for i, check in enumerate(groups)]
        if linked and active.result.get("plotKind"):
            # A data-table template uses load_results, which doesn't know about
            # the shared database's panel prefixes. Freeze its native artists.
            raw = active.worker.call("capture", edits=doc["edits"], preserve_ids=True)
        else:
            raw = studio.capture(session)
        return [(raw, transfer_contract(scene))]


def _letter(index):
    result = ""
    while index:
        index, digit = divmod(index - 1, 26)
        result = chr(97 + digit) + result
    return result


def _renderer(source, name, imports):
    """Hoist only unconditional imports. Leave local and optional imports in scope."""
    tree = ast.parse(source)
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise ValueError("Expected one generated plotting function.")
    fn = tree.body[0]
    lines = source.splitlines(keepends=True)
    lines[fn.lineno - 1] = lines[fn.lineno - 1].replace(f"def {fn.name}(", f"def {name}(", 1)
    for node in fn.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.setdefault(ast.unparse(node), None)
            for i in range(node.lineno - 1, node.end_lineno):
                lines[i] = ""
    code = "".join(lines).rstrip()
    compile(code, "figure.ipynb", "exec")
    return code


def _prepare(parts, folder):
    from .page_export import _merge, _scope_loader
    from .transport import _schema

    path = folder / "results.sqlite"
    imports = {"import matplotlib.pyplot as plt": None, "import numpy as np": None}
    plots = []
    multiple = len(parts) > 1
    connection = closing(sqlite3.connect(path)) if multiple else nullcontext()
    with connection as db:
        if multiple:
            _schema(db)
            db.execute("CREATE TABLE sources(prefix TEXT PRIMARY KEY, name TEXT)")
        for index, (raw, check) in enumerate(parts, 1):
            letter = _letter(index) if multiple else ""
            title = f"Figure1.({letter})" if multiple else "Figure1"
            name = f"make_figure_1{letter}"
            with ZipFile(BytesIO(raw)) as z:
                source = z.read("figure.py").decode("utf8")
                part = folder / "panel.sqlite" if multiple else path
                part.write_bytes(z.read("results.sqlite"))
            if multiple:
                _merge(db, part, index, title)
                source = _scope_loader(source, index, name)
            plots.append((title, name, _renderer(source, name, imports), check))
        if multiple:
            db.commit()
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Notebook data exceeds the export size limit.")
    return "\n".join(imports), plots


def _preview(folder, code, name, expected, timeout):
    """Replay the actual exported definition with the shared DB in an isolated worker."""
    from .studio import Studio
    from .transport import check_transfer, transfer_contract

    doc = {"source": code, "cwd": str(folder), "filename": "figure.py", "entry": name}
    with closing(Studio(doc, timeout=timeout)) as verifier:
        scene = verifier.run(width=900)["scene"]
        check_transfer(expected, transfer_contract(scene))
        return scene["image"].removeprefix("data:image/png;base64,")


def _code(key, source, outputs=None):
    return {
        "cell_type": "code",
        "id": key,
        "metadata": {},
        "execution_count": None,
        "source": source.splitlines(keepends=True),
        "outputs": outputs or [],
    }


def export_notebook(studio, session):
    """Return only a notebook and its sibling database. Never run the original input again."""
    parts = _parts(studio, session)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        imports, plots = _prepare(parts, folder)
        if sum(len(code.encode()) for _, _, code, _ in plots) > MAX_TEXT:
            raise ValueError("Notebook code exceeds the export size limit.")
        cells = [_code("imports", imports)]
        for title, name, code, check in plots:
            image = _preview(folder, imports + "\n\n" + code, name, check, studio.timeout)
            cells.append(
                {
                    "cell_type": "markdown",
                    "id": "title-" + name,
                    "metadata": {},
                    "source": ["## " + title],
                }
            )
            cells.append(_code(name, code))
            call = f'{name.removeprefix("make_")} = {name}("results.sqlite")\nplt.show()'
            output = {"output_type": "display_data", "data": {"image/png": image}, "metadata": {}}
            cells.append(_code("run-" + name, call, [output]))
        notebook = {
            "nbformat": 4,
            "nbformat_minor": 5,
            "cells": cells,
            "metadata": {
                "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}
            },
        }
        data = json.dumps(notebook, ensure_ascii=False, allow_nan=False, indent=1).encode("utf8")
        if len(data) > MAX_BYTES:
            raise ValueError("Notebook previews exceed the export size limit.")
        blob = BytesIO()
        with ZipFile(blob, "w", ZIP_DEFLATED, compresslevel=1) as z:
            z.writestr("figure.ipynb", data)
            z.write(folder / "results.sqlite", "results.sqlite")
        return blob.getvalue()
