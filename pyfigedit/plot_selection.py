"""Preserve the selected measurements, not reconstructed drawing primitives."""

from __future__ import annotations

import io
import json
import math
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from .plot_data import GRIDS, _quote, _sqlite
from .workspace import MAX_BYTES, MAX_TEXT

# Plain SQL rows are a convenience alongside the exact, typed and masked arrays.
# Do not multiply storage or startup time for large datasets unless requested.
AUTO_ROWS = 100_000


def selection(dataset, spec, info, caption, series):
    """Record only the chosen fields. Unselected columns and rows stay private."""
    labels = dataset.names

    def name(v, default="Index"):
        return labels.get(spec.get(v), default)

    fields = {}
    mode = info["kind"]
    if mode in GRIDS:
        fields["field"] = dict(x=name("x"), y=name("y"), z=name("matrix"))
    else:
        ys = spec["ys"]
        for i, key in enumerate(series):
            columns = dict(x=name("x"), y=labels[ys[i % len(ys)]])
            if mode == "points3d":
                columns["z"] = name("z")
            if spec.get("error"):
                columns["error"] = name("error")
            if spec.get("split"):
                group, values, _ = dataset.groups[spec["split"]]
                columns["group"] = group
                columns["value"] = values[i // len(ys)]
            if spec.get("filter"):
                columns["group"] = dataset.groups[spec["filter"]][0]
                columns["value"] = spec["value"]
            if columns.get("group") and any(
                n == columns["group"] and dataset.values[k].dtype.kind in "iu"
                for k, n in labels.items()
            ):
                columns["groupType"] = "integer"
            fields[key] = columns
    return dict(version=1, settings=info, fields=fields, description=caption)


def read_mapping(db):
    # Optional metadata must never make an otherwise valid results DB unusable.
    try:
        row = db.execute(
            "SELECT mapping FROM import_info WHERE length(mapping)<=262144 LIMIT 1"
        ).fetchone()
        if row and isinstance(row[0], str):
            obj = json.loads(row[0])
            if (
                isinstance(obj, dict)
                and isinstance(obj.get("fields"), dict)
                and obj.get("version") == 1
            ):
                fields = obj["fields"]
                if not 1 <= len(fields) <= 24:
                    return {}
                for key, values in fields.items():
                    if not isinstance(values, dict) or not all(
                        isinstance(s, str) and len(s) <= 500 for s in values.values()
                    ):
                        return {}
                settings = obj.get("settings")
                if isinstance(settings, dict) and all(
                    isinstance(v, str) and len(v) < 1024 for v in settings.values()
                ):
                    return obj
    except (sqlite3.Error, ValueError, RecursionError):
        pass
    return {}


def source_credits(path):
    with closing(_sqlite(path)) as ref:
        if ref.execute(
            "SELECT 1 FROM sqlite_master WHERE name='sources' AND type='table'"
        ).fetchone():
            return ref.execute(
                "SELECT authors,url,license,changes FROM sources LIMIT 128"
            ).fetchall()
    return []


def _unique_headers(names):
    seen = set()
    for raw in names:
        base = (raw or "Value").replace("\0", " ")[:180]
        name = base
        i = 1
        while name.casefold() in seen:
            i += 1
            name = f"{base} ({i})"
        seen.add(name.casefold())
        yield _quote(name)


def _number(value):
    if np.ma.is_masked(value):
        return None
    if isinstance(value, (int, np.integer, np.bool_)):
        n = int(value)
        # SQLite has no unsigned 64-bit integer storage class.
        return n if -(2**63) <= n < 2**63 else str(n)
    if isinstance(value, (float, np.floating)) and math.isfinite(value):
        return float(value)
    return None


def _wide_rows(db, arrays, mapping, requested):
    """Build ordinary SQLite rows in original units, including group/filter values."""
    fields = mapping["fields"]
    first = next(iter(fields.values()))
    if "field" in arrays:
        field = arrays["field"]
        if field["z"].size > AUTO_ROWS and not requested:
            return

        def rows():
            for i, y in enumerate(field["y"]):
                for j, x in enumerate(field["x"]):
                    yield _number(x), _number(y), _number(field["z"][i, j])

        headers = [first["x"], first["y"], first["z"]]
        types = [field[k].dtype.kind for k in ("x", "y", "z")]
    else:
        if sum(len(s["x"]) for s in arrays.values()) > AUTO_ROWS and not requested:
            return
        groups = {}
        for key, columns in fields.items():
            groups.setdefault(columns.get("value"), []).append(key)
        first_group = next(iter(groups.values()))
        headers = [first["x"]] + [fields[key]["y"] for key in first_group]
        types = [arrays[first_group[0]]["x"].dtype.kind] + [
            arrays[k]["y"].dtype.kind for k in first_group
        ]
        extra = [role for role in ("error", "z") if role in first]
        headers.extend(first[k] for k in extra)
        types.extend(arrays[first_group[0]][k].dtype.kind for k in extra)
        if "group" in first:
            headers.append(first["group"])
            types.append("i" if first.get("groupType") == "integer" else "s")

        def rows():
            for group, keys in groups.items():
                sample = arrays[keys[0]]
                columns = [
                    sample["x"],
                    *(arrays[k]["y"] for k in keys),
                    *(sample[k] for k in extra),
                ]
                for row in zip(*columns, strict=True):
                    values = tuple(map(_number, row))
                    yield (*values, group) if group is not None else values

    # Use TEXT for a string group so e.g. specimen '007' keeps its leading zeros.
    # With unsigned arrays leave values untyped to allow a 64-bit decimal string.
    names = [
        n + {"i": " INTEGER", "b": " INTEGER", "f": " REAL", "s": " TEXT"}.get(k, "")
        for n, k in zip(_unique_headers(headers), types, strict=True)
    ]
    db.execute("CREATE TABLE measurements(" + ", ".join(names) + ")")
    db.executemany(
        "INSERT INTO measurements VALUES(" + ",".join("?" for _ in headers) + ")", rows()
    )


def write_selection(path, arrays, mapping, credits=(), *, readable=False):
    from .transport import _point_rows, save_results

    settings = mapping["settings"]
    save_results(path, {"plot": arrays})
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("The selected values are too large. Choose fewer columns.")
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            "UPDATE panels SET title=?,xlabel=?,ylabel=?",
            (settings["title"], settings["xlabel"], settings["ylabel"]),
        )
        for key, s in arrays.items():
            label = str(s.get("label", settings.get("zlabel", "")))
            db.execute(
                "UPDATE series_info SET label=?,kind=? WHERE series=?",
                (label, settings["kind"], key),
            )
        db.execute(
            "CREATE TABLE import_info (source_file TEXT, table_name TEXT, description TEXT, mapping TEXT)"
        )
        db.execute(
            "INSERT INTO import_info VALUES(?,?,?,?)",
            (
                settings["origin"],
                settings["table"],
                mapping["description"],
                json.dumps(mapping, ensure_ascii=False),
            ),
        )
        if credits:
            db.execute("CREATE TABLE sources(authors TEXT,url TEXT,license TEXT,changes TEXT)")
            db.executemany("INSERT INTO sources VALUES(?,?,?,?)", credits)
        _wide_rows(db, arrays, mapping, readable)
        if readable and settings["kind"] in ("line", "scatter", "points3d"):
            db.execute(
                "CREATE TABLE plot_points(panel TEXT, series TEXT, sample_index INTEGER, x NUMERIC, y NUMERIC, z NUMERIC, PRIMARY KEY(panel,series,sample_index)) WITHOUT ROWID"
            )
            for key, s in arrays.items():
                _point_rows(db, "plot", str(s["label"]), s)
        db.commit()
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("The database exceeds 512 MiB. Use fewer series or omit extra rows.")


def template_mapping(doc, folder):
    """Recognize the bundled drawing code exactly, never by a file name or comment."""
    from .plot_code import portable_plot

    path = Path(folder) / "results.sqlite"
    if (
        doc.get("arguments")
        or doc.get("cwd")
        or not path.is_file()
        or doc.get("entry") not in ("", "make_figure")
    ):
        return None
    try:
        with closing(_sqlite(path)) as db:
            mapping = read_mapping(db)
            if not mapping:
                return None
            expected = portable_plot(mapping, {})[0]
            if expected and doc.get("source") == expected:
                return mapping
    except (
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        RecursionError,
        sqlite3.Error,
        OSError,
    ):
        pass
    return None


def plot_pair(runner, edits, readable, *, only_database=False):
    """Rebuild a clean DB from the actual selected arrays. Do not copy arbitrary SQL tables."""
    from . import load_results
    from .plot_code import portable_plot

    mapping = dict(runner.plot_mapping)
    path = runner.folder / "results.sqlite"
    data = load_results(path)["plot"]
    arrays = {}
    for key, roles in mapping["fields"].items():
        columns = {role: data[key][role] for role in ("x", "y", "z", "error") if role in roles}
        if key != "field":
            columns["label"] = data[key]["label"]
        arrays[key] = columns
    source = None
    mapping.pop("rendered", None)
    mapping.pop("targets", None)
    if not only_database:
        source, combined, targets = portable_plot(runner.plot_mapping, edits, runner.engine._nodes)
        if combined:
            mapping["rendered"] = combined
        if targets:
            mapping["targets"] = targets
    if source and len(source.encode()) > MAX_TEXT:
        raise ValueError("Result source exceeds 12 MiB.")
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "results.sqlite"
        write_selection(out, arrays, mapping, source_credits(path), readable=readable)
        if only_database:
            return out.read_bytes()
        buf = io.BytesIO()
        with ZipFile(buf, "w", ZIP_DEFLATED) as z:
            z.writestr("figure.py", source)
            z.write(out, "results.sqlite")
        return buf.getvalue()
