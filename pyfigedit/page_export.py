"""Merge independently frozen source tabs into one renderer and one results DB."""

from __future__ import annotations

import ast
import io
import pprint
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from textwrap import indent
from zipfile import ZIP_DEFLATED, ZipFile

from .presentation import VIEW_TABLE, clean_edits
from .transport import _schema
from .workspace import MAX_BYTES, MAX_TEXT


def _scope_loader(source, index, function_name):
    """Use a private function and table namespace for each source's own loader."""
    tree = ast.parse(source)
    fn = tree.body[0]
    loader = next(
        (n for n in ast.walk(fn) if isinstance(n, ast.FunctionDef) and n.name == "load_panel"), None
    )
    if (
        len(tree.body) != 1
        or not isinstance(fn, ast.FunctionDef)
        or fn.name != "make_figure"
        or not loader
    ):
        raise ValueError("The panel has no portable results loader.")
    prefix = f"p{index}/"
    lines = source.splitlines()
    lines[fn.lineno - 1] = lines[fn.lineno - 1].replace("def make_figure(", f"def {function_name}(", 1)
    padding = " " * loader.body[0].col_offset
    lines[loader.body[0].lineno - 1 : loader.body[0].lineno - 1] = [
        padding + f"panel = {prefix!r} + panel",
        padding + f"expected = {{k: ({prefix!r} + v[0], *v[1:]) for k,v in expected.items()}}",
    ]
    return "\n".join(lines)


def _merge(db, path, index, name):
    prefix = f"p{index}/"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        src.execute("PRAGMA trusted_schema=OFF")
        if src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='view_precision'").fetchone():
            db.execute(VIEW_TABLE)
            db.executemany(
                "INSERT INTO view_precision VALUES(?,?)",
                ((prefix + p, settings) for p, settings in src.execute(
                    "SELECT panel,settings FROM view_precision"
                )),
            )
        db.executemany(
            "INSERT INTO panels VALUES(?,?,?,?)",
            (
                (prefix + p, title, x, y)
                for p, title, x, y in src.execute("SELECT panel,title,xlabel,ylabel FROM panels")
            ),
        )
        db.executemany(
            "INSERT INTO series_info VALUES(?,?,?,?,?,?,?)",
            (
                (prefix + p, s, prefix + gid, k, l, x, y)
                for p, s, gid, k, l, x, y in src.execute(
                    "SELECT panel,series,gid,kind,label,x_unit,y_unit FROM series_info"
                )
            ),
        )
        db.executemany(
            "INSERT INTO results VALUES(?,?,?,?,?,?,?)",
            (
                (prefix + p, *fields)
                for p, *fields in src.execute(
                    "SELECT panel,series,field,dtype,shape,data,mask FROM results"
                )
            ),
        )
        db.execute("INSERT INTO sources VALUES(?,?)", (prefix, name))


def combine(doc, parts):
    """Keep per-panel queries independent, including identically named files and gids."""
    code = [
        'def make_figure(database="results.sqlite"):',
        '    """Rebuild the page from the final plotted results. Requires PyFigEdit."""',
        "    from pyfigedit.composition import make_page",
        "",
    ]
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        database = root / "results.sqlite"
        with closing(sqlite3.connect(database)) as db:
            _schema(db)
            db.execute("CREATE TABLE sources(prefix TEXT PRIMARY KEY, name TEXT)")
            for index, (tab, (name, pair)) in enumerate(parts.items(), 1):
                with ZipFile(io.BytesIO(pair)) as z:
                    source = z.read("figure.py").decode("utf8")
                    code.append(indent(_scope_loader(source, index, f"draw_{index}"), "    "))
                    code.append("")
                    path = root / f"source_{index}.sqlite"
                    path.write_bytes(z.read("results.sqlite"))
                    _merge(db, path, index, name)
            db.commit()
        links = {tab: f"source_{index}" for index, tab in enumerate(parts, 1)}
        edits = {key: dict(value) for key, value in doc["edits"].items()}
        for spec in edits.values():
            if spec.get("kind") == "panel":
                spec["sourceTab"] = links[spec["sourceTab"]]
        code.append("    panels = {")
        for index, tag in enumerate(links.values(), 1):
            code.append(f"        {tag!r}: draw_{index}(database),")
        code.append("    }")
        spec = pprint.pformat(clean_edits(edits), sort_dicts=False, width=88, compact=True)
        code.append(indent("layout = " + spec, "    "))
        code.append("    return make_page(panels, layout)")
        source = "\n".join(code) + "\n"
        compile(source, "figure.py", "exec")
        if database.stat().st_size > MAX_BYTES or len(source.encode()) > MAX_TEXT:
            raise ValueError("Combined results exceed the export size limit.")
        stream = io.BytesIO()
        with ZipFile(stream, "w", ZIP_DEFLATED) as z:
            z.writestr("figure.py", source)
            z.write(database, "results.sqlite")
        return stream.getvalue()
