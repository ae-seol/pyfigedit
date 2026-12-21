"""Data-only imports. Inspect a private copy in a worker, never execute the input."""

from __future__ import annotations

import csv
import io
import math
import re
import sqlite3
import zipfile
from array import array
from contextlib import closing
from pathlib import Path

import numpy as np

from .workspace import MAX_BYTES

TEXT_TYPES = {".csv", ".tsv", ".txt", ".dat"}
SQL_TYPES = {".sqlite", ".sqlite3", ".db"}
SUPPORTED = TEXT_TYPES | SQL_TYPES | {".npy", ".npz"}
CHARTS = {"line", "scatter", "bar", "points3d", "map", "surface", "contour", "contour3d"}
GRIDS = {"map", "surface", "contour", "contour3d"}
BLANK = {"", "na", "nan", "n/a", "null", "none", "-", "—"}
MAX_COLUMNS = 512


def _real(v):
    if v is None:
        return float("nan")
    if isinstance(v, str):
        v = v.strip()
        if v.lower() in BLANK:
            return float("nan")
        v = v.replace("−", "-")
    if isinstance(v, (bytes, bytearray)):
        raise ValueError("Binary field")
    n = float(v)
    if not math.isfinite(n):
        return float("nan")
    if (
        abs(n) > 2**53
        and isinstance(v, (int, str))
        and re.fullmatch(r"[+-]?\d+", str(v))
        and int(n) != int(v)
    ):
        raise ValueError("Integer cannot be represented exactly")
    return n


def _is_number(value):
    try:
        return math.isfinite(_real(value))
    except (TypeError, ValueError, OverflowError):
        return False


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, (bytes, bytearray)):
        return "(binary)"
    if isinstance(v, (int, float, np.number)) and not np.isfinite(v):
        return ""
    return str(v)[:100]


def _check_npy(stream, size):
    # Validate the declared array size before numpy can allocate it.
    v = np.lib.format.read_magic(stream)
    header = {
        (1, 0): np.lib.format.read_array_header_1_0,
        (2, 0): np.lib.format.read_array_header_2_0,
    }.get(v)
    if header is None:
        if v != (3, 0):
            raise ValueError("Unsupported NumPy array header.")
        shape, _, dtype = np.lib.format._read_array_header(stream, v)
    else:
        shape, _, dtype = header(stream)
    if dtype.hasobject:
        raise ValueError(
            "Object arrays cannot be opened as numeric data. Save numeric arrays without pickle."
        )
    n = math.prod(shape) * dtype.itemsize
    if n > MAX_BYTES or n > size - stream.tell():
        raise ValueError("The NumPy header does not match the available array data.")
    return n


def _numeric_arrays(path):
    if path.suffix.lower() == ".npy":
        with path.open("rb") as f:
            _check_npy(f, path.stat().st_size)
        yield path.stem, np.load(path, allow_pickle=False)
        return
    with zipfile.ZipFile(path) as raw:
        members = [m for m in raw.infolist() if m.filename.endswith(".npy")]
        if (
            not members
            or len(members) > MAX_COLUMNS
            or len({m.filename for m in members}) != len(members)
        ):
            raise ValueError("Choose an NPZ with 1–512 uniquely named arrays.")
        if sum(m.file_size for m in members) > MAX_BYTES:
            raise ValueError("Uncompressed arrays exceed 512 MiB.")
        for m in members:
            with raw.open(m) as f:
                _check_npy(f, m.file_size)
        for m in members:
            with raw.open(m) as f:
                yield m.filename[:-4], np.load(f, allow_pickle=False)


def _sqlite(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA query_only=ON")
    return db


def _quote(name):
    return '"' + name.replace('"', '""') + '"'


def _label(value):
    if not isinstance(value, str) or len(value) > 240 or "\0" in value:
        raise ValueError("Use a label of up to 240 characters.")
    return value.strip()


class Dataset:
    def __init__(self, path):
        self.path = Path(path)
        self.ext = self.path.suffix.lower()
        self.tables = []
        self.table = ""
        self.header = None
        self.encoding = ""
        self.delimiter = ""
        self.native = False
        if self.ext not in SUPPORTED:
            raise ValueError("Choose a text table, SQLite database, NPY or NPZ file.")
        if not self.path.stat().st_size:
            raise ValueError("This file is empty.")
        if self.path.stat().st_size > MAX_BYTES:
            raise ValueError("File exceeds 512 MiB.")
        if self.ext in SQL_TYPES:
            try:
                with closing(_sqlite(self.path)) as db:
                    self.tables = [
                        row[0]
                        for row in db.execute(
                            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                            "AND sql IS NOT NULL AND upper(ltrim(sql)) NOT LIKE 'CREATE VIRTUAL TABLE%' ORDER BY name LIMIT 513"
                        )
                    ]
                    if len(self.tables) > MAX_COLUMNS:
                        raise ValueError("Choose a database with at most 512 user tables.")
                    if {"panels", "series_info", "results"}.issubset(self.tables):
                        fields = {r[1] for r in db.execute("PRAGMA table_info(results)")}
                        self.native = {
                            "panel",
                            "series",
                            "field",
                            "data",
                            "dtype",
                            "shape",
                            "mask",
                        }.issubset(fields)
                        if self.native:
                            self.tables = ["results"] + [
                                k
                                for k in self.tables
                                if k not in ("results", "panels", "series_info")
                            ]
                    if not self.native:
                        # A readme or calibration note may sort ahead of a numeric table.
                        # Keep all table choices and prefer the first with measurements.
                        for table in self.tables:
                            try:
                                rows = db.execute("SELECT * FROM " + _quote(table) + " LIMIT 8")
                                if any(any(_is_number(v) for v in row) for row in rows):
                                    self.tables.remove(table)
                                    self.tables.insert(0, table)
                                    break
                            except sqlite3.Error:
                                continue
            except sqlite3.Error as e:
                raise ValueError(
                    "Cannot read this SQLite file. Open a complete database copy."
                ) from e
            if not self.tables:
                raise ValueError("No ordinary tables found in this SQLite database.")

    def inspect(self, table=None, header=None):
        self.values = {}
        self.names = {}
        self.groups = {}
        self.roles = {}
        self.recipe = {}
        self.examples = []
        self.notes = []
        self.row_count = 0
        self.table = ""
        self.header = None
        if self.ext in SQL_TYPES:
            self.table = self.tables[0] if table is None else table
            if not isinstance(self.table, str) or self.table not in self.tables:
                raise ValueError("Choose a listed table.")
            with closing(_sqlite(self.path)) as db:
                if self.native and self.table == "results":
                    self._read_results(db)
                else:
                    cur = db.execute("SELECT * FROM " + _quote(self.table))
                    self._records([c[0] for c in cur.description], cur)
        elif self.ext in TEXT_TYPES:
            self._read_text(header)
        else:
            try:
                for name, a in _numeric_arrays(self.path):
                    self._array(name, a)
            except (zipfile.BadZipFile, EOFError, UnicodeError) as exc:
                raise ValueError(
                    "Cannot open this NumPy file. Check the array or archive."
                ) from exc
        columns = []
        matrices = []
        for key, data in self.values.items():
            item = {
                "id": key,
                "name": self.names[key],
                "shape": list(data.shape),
                "dtype": str(data.dtype),
            }
            item.update(self.roles.get(key, {}))
            if data.ndim == 1:
                columns.append(item)
            else:
                matrices.append(item)
        if not self.examples and columns:
            ids = [c["id"] for c in columns[:12]]
            self.examples = [
                [_cell(self.values[k][i]) if i < len(self.values[k]) else "" for k in ids]
                for i in range(min(5, max(len(self.values[k]) for k in ids)))
            ]
            self.headers = [self.names[k] for k in ids]
        elif not self.examples and matrices:
            a = self.values[matrices[0]["id"]]
            self.headers = [str(i + 1) for i in range(min(8, a.shape[1]))]
            self.examples = [list(map(_cell, row)) for row in a[:5, :8]]
        if not columns and not matrices:
            self.notes.append(
                "No numeric series found. Check the header or choose a different table."
            )
        return dict(
            name=self.path.name,
            columns=columns,
            matrices=matrices,
            tables=self.tables,
            table=self.table,
            header=self.header,
            encoding=self.encoding,
            delimiter=self.delimiter,
            rows=self.row_count,
            headers=getattr(self, "headers", []),
            preview=self.examples,
            notes=self.notes[:12],
            native=self.native,
            recipe=self.recipe,
            groups=[
                {"id": key, "name": name, "values": values}
                for key, (name, values, _) in self.groups.items()
            ],
        )

    def _array(self, name, data):
        arr = np.asanyarray(data)
        if arr.dtype.names:
            for sub in arr.dtype.names:
                if arr[sub].ndim == 1:
                    self._array(sub, arr[sub])
            return
        if not arr.size or arr.ndim not in (1, 2) or arr.dtype.kind not in "biuf":
            self.notes.append(f"Skipped {name} · use a 1D or 2D real numeric array.")
            return
        if arr.ndim == 2 and 1 in arr.shape:
            arr = arr.reshape(-1)
        if len(self.values) >= MAX_COLUMNS:
            raise ValueError("Too many arrays. Select fewer columns.")
        key = "v" + str(len(self.values))
        self.values[key] = arr
        self.names[key] = str(name)[:180]
        self.row_count = max(self.row_count, arr.shape[0])
        if arr.ndim == 2 and arr.shape[1] <= 16 and arr.shape[0] > 1:
            for j in range(arr.shape[1]):
                if len(self.values) >= MAX_COLUMNS:
                    break
                self._array(f"{name} [{j}]", arr[:, j])
        return key

    def _read_results(self, db):
        from .plot_selection import read_mapping

        mapping = read_mapping(db)
        self.recipe = mapping.get("settings", {})
        if self.recipe.get("filter"):
            self.notes.append("Selected rows · " + self.recipe["filter"])
        if self.recipe.get("split"):
            self.notes.append(
                "Grouped by "
                + self.recipe["split"]
                + ". Select measurements to change the grouping."
            )
        xkeys = {}
        shared = {}
        total = 0
        for panel, series, field, b, mask in db.execute(
            "SELECT panel,series,field,data,mask FROM results ORDER BY panel,series,field LIMIT 513"
        ):
            if not isinstance(b, bytes):
                raise ValueError("Invalid stored array.")
            total += len(b)
            if total > MAX_BYTES:
                raise ValueError("Stored arrays exceed the size limit.")
            stream = io.BytesIO(b)
            _check_npy(stream, len(b))
            stream.seek(0)
            a = np.load(stream, allow_pickle=False)
            if a.dtype.kind not in "biuf" or a.ndim == 0:
                continue
            if mask is not None:
                if not isinstance(mask, bytes):
                    raise ValueError("Invalid data mask.")
                total += len(mask)
                if total > MAX_BYTES:
                    raise ValueError("Stored arrays exceed the size limit.")
                source = io.BytesIO(mask)
                _check_npy(source, len(mask))
                source.seek(0)
                m = np.load(source, allow_pickle=False)
                if m.shape != a.shape or m.dtype.kind != "b":
                    raise ValueError("Invalid data mask.")
                a = np.ma.array(a, mask=m)
            meta = mapping.get("fields", {}).get(series, {}) if panel == "plot" else {}
            name = meta.get(field) or f"{panel} / {series} / {field}"
            if self.recipe.get("split") and field in ("x", "y", "z", "error"):
                name += " · " + meta.get("value", "")
            # Multiple traces commonly reference one identical time vector. It
            # belongs to X once and must never appear as a measured Y series.
            if field == "x" and a.ndim == 1:
                candidate = shared.get((panel, len(a)))
                if candidate:
                    other = self.values[candidate]
                    if (
                        other.dtype == a.dtype
                        and np.array_equal(np.ma.getdata(a), np.ma.getdata(other), equal_nan=True)
                        and np.array_equal(np.ma.getmaskarray(a), np.ma.getmaskarray(other))
                    ):
                        xkeys[(panel, series)] = candidate
                        continue
            key = self._array(name, a)
            if key:
                if field == "x" and a.ndim == 1:
                    shared.setdefault((panel, len(a)), key)
                    xkeys[(panel, series)] = key
                self.roles[key] = dict(
                    role=field, series=str(series), xid=xkeys.get((panel, series))
                )

    def _read_text(self, header):
        with self.path.open("rb") as f:
            sample = f.read(65536)
        if sample.startswith((b"\xff\xfe", b"\xfe\xff")):
            self.encoding = "utf-16"
        else:
            import codecs

            try:
                codecs.getincrementaldecoder("utf-8-sig")().decode(sample, False)
            except UnicodeError:
                self.encoding = "cp949"
            else:
                self.encoding = "utf-8-sig"
        with self.path.open("r", encoding=self.encoding, newline="") as f:
            first = next(
                (line for line in f if line.strip() and not line.lstrip().startswith("#")), ""
            )
            if not first:
                raise ValueError("No rows found in this file.")
            if self.ext == ".tsv":
                sep = "\t"
            else:
                sep = max((",", "\t", ";"), key=first.count)
            if sep not in first and self.ext in (".txt", ".dat"):
                sep = " "
            self.delimiter = sep
            f.seek(0)
            lines = (row for row in f if row.strip() and not row.lstrip().startswith("#"))
            records = (
                csv.reader(lines, delimiter=sep, skipinitialspace=True)
                if sep != " "
                else (s.split() for s in lines)
            )
            first_row = next(records, [])
            self.header = (
                (not any(_is_number(v) for v in first_row)) if header is None else bool(header)
            )
            if self.header:
                names = first_row
            else:
                from itertools import chain

                names = ["Column " + str(i + 1) for i in range(len(first_row))]
                records = chain([first_row], records)
            self._records(names, records)

    def _records(self, names, records):
        if not 1 <= len(names) <= MAX_COLUMNS:
            raise ValueError("Choose a table with 1–512 columns.")
        labels = []
        counts = {}
        used = set()
        for i, n in enumerate(names):
            name = str(n).strip()[:155] or f"Column {i + 1}"
            counts[name] = counts.get(name, 0) + 1
            label = name if counts[name] == 1 else f"{name} ({counts[name]})"
            while label in used:
                counts[name] += 1
                label = f"{name} ({counts[name]})"
            labels.append(label)
            used.add(label)
        self.headers = labels[:12]
        numbers = [array("d") for n in labels]
        integers = [self.ext in SQL_TYPES for n in labels]
        groups = [{} for n in labels]
        codes = [bytearray() for n in labels]
        for pos, row in enumerate(records, 1):
            if pos * len(names) > MAX_BYTES // 10:
                raise ValueError(
                    "Table too large for a direct plot. Load selected columns with Python."
                )
            if len(row) != len(labels):
                raise ValueError(
                    f"Row {pos + int(bool(self.header))} has {len(row)} columns. Expected {len(labels)}."
                )
            if pos <= 5:
                self.examples.append([_cell(v) for v in row[:12]])
            for i, value in enumerate(row):
                if numbers[i] is not None:
                    if integers[i] and type(value) is not int:
                        integers[i] = False
                    try:
                        numbers[i].append(_real(value))
                    except (ValueError, TypeError, OverflowError):
                        numbers[i] = None
                if groups[i] is not None:
                    text = _cell(value)
                    if (
                        not text
                        or isinstance(value, bytes)
                        or len(str(value)) > 100
                        or len(groups[i]) >= 40
                        and text not in groups[i]
                    ):
                        groups[i] = codes[i] = None
                    else:
                        codes[i].append(groups[i].setdefault(text, len(groups[i])))
            self.row_count = pos
        if not self.row_count:
            self.notes.append("This table has no data rows.")
            return
        excluded = []
        for j, name in enumerate(labels):
            if (
                groups[j]
                and len(groups[j]) > 1
                and (len(groups[j]) < self.row_count or numbers[j] is None)
            ):
                self.groups["g" + str(j)] = (
                    name,
                    list(groups[j]),
                    np.frombuffer(codes[j], dtype="u1"),
                )
            if numbers[j] is not None:
                a = np.frombuffer(numbers[j], dtype="d")
                if np.isfinite(a).any():
                    if integers[j]:
                        a = a.astype(np.int64)
                    self._array(name, a)
                    continue
            excluded.append(name)
        if excluded:
            omitted = [
                name for name in excluded if name not in {g[0] for g in self.groups.values()}
            ]
            if omitted:
                self.notes.append("Text or empty columns: " + ", ".join(omitted[:8]))

    def select(self, spec):
        if not isinstance(spec, dict) or spec.get("kind") not in CHARTS:
            raise ValueError("Select a chart type.")
        chart = spec["kind"]
        if spec.get("table", self.table) != self.table:
            raise ValueError("The selected table changed.")
        cmap = spec.get("cmap", "viridis")
        if cmap not in ("viridis", "magma", "plasma", "cividis", "coolwarm", "inferno", "turbo"):
            raise ValueError("Choose a listed color map.")

        def vector(key, length):
            if key in (None, "", "_index"):
                return np.arange(length)
            a = self.values.get(key)
            if a is None or a.ndim != 1 or len(a) != length:
                raise ValueError(f"Choose a column of length {length}.")
            return a

        def label(key, col):
            return _label(spec.get(key, self.names.get(col, "Index")))

        def valid(a):
            return np.isfinite(np.ma.asarray(a, dtype="d").filled(np.nan))

        result = {}
        xkey = spec.get("x")
        info = {
            "kind": chart,
            "title": _label(spec.get("title", "")),
            "xlabel": label("xlabel", xkey),
            "cmap": cmap,
            "origin": self.path.name,
            "table": self.table,
        }
        width = spec.get("width", "auto")
        if width not in ("auto", "single", "double"):
            raise ValueError("Choose a figure width.")
        if width != "auto":
            info["width"] = width
        message = ""
        if chart in GRIDS:
            zkey = spec.get("matrix")
            z = self.values.get(zkey)
            if z is None or z.ndim != 2 or min(z.shape) < 2:
                raise ValueError("Choose a 2D array of at least 2 × 2.")
            if not valid(z).any():
                raise ValueError("This matrix has no finite measurements.")
            x, y = vector(xkey, z.shape[1]), vector(spec.get("y"), z.shape[0])
            for name, coord in (("X", x), ("Y", y)):
                if not valid(coord).all():
                    raise ValueError(
                        name + " coordinates contain gaps. Choose another vector or Index."
                    )
                ds = np.diff(coord.astype(float))
                if not ((ds > 0).all() or (ds < 0).all()):
                    raise ValueError(
                        name
                        + " coordinates need to increase or decrease consistently. Choose Index for array positions."
                    )
            info.update(ylabel=label("ylabel", spec.get("y")), zlabel=label("zlabel", zkey))
            result["field"] = {"x": x, "y": y, "z": np.ma.masked_invalid(z)}
            message = f"{z.shape[0]:,} rows × {z.shape[1]:,} columns"
            if chart == "surface" and max(z.shape) > 150:
                message += " · Surface display sampled to 150 per axis. Full matrix saved."
        else:
            ys = spec.get("ys")
            if not isinstance(ys, list) or not ys or len(set(ys)) != len(ys) or len(ys) > 24:
                raise ValueError("Choose 1–24 distinct Y columns.")
            if chart in ("points3d", "bar") and len(ys) != 1:
                raise ValueError("Choose one Y column for this chart.")
            y0 = self.values.get(ys[0])
            if y0 is None or y0.ndim != 1:
                raise ValueError("Choose a numeric Y column.")
            n = len(y0)
            x = vector(xkey, n)
            where = spec.get("filter")
            rows = slice(None)
            if where:
                group = self.groups.get(where)
                if not group or spec.get("value") not in group[1]:
                    raise ValueError("Select a filter value.")
                rows = group[2] == group[1].index(spec["value"])
                if len(rows) != n or not rows.any():
                    raise ValueError("No matching rows.")
                info["filter"] = group[0] + " = " + spec["value"]
            x = x[rows]
            info["ylabel"] = _label(spec.get("ylabel", self.names[ys[0]] if len(ys) == 1 else ""))
            gap_count = 0
            for j, key in enumerate(ys):
                if not key or key not in self.values or key == xkey:
                    raise ValueError("X and Y must be different numeric columns.")
                y = vector(key, n)[rows]
                ok = valid(x) & valid(y)
                values = dict(x=x, y=y, label=self.names[key])
                if chart == "points3d":
                    zkey = spec.get("z")
                    if zkey not in self.values or zkey in (key, xkey):
                        raise ValueError("Choose a distinct Z column.")
                    z = vector(zkey, n)[rows]
                    values["z"] = z
                    ok &= valid(z)
                    info["zlabel"] = label("zlabel", zkey)
                if spec.get("error"):
                    if chart not in ("line", "scatter") or len(ys) != 1:
                        raise ValueError("Select a single series for error bars.")
                    err = vector(spec["error"], n)[rows]
                    if np.any(err[valid(err)] < 0):
                        raise ValueError("Error bars need nonnegative values.")
                    values["error"] = err
                if not ok.any():
                    raise ValueError(f"No finite coordinate pairs for {self.names[key]}.")
                if chart == "bar" and len(y) > 4000:
                    raise ValueError("Use a line or scatter plot for more than 4,000 bars.")
                gap_count += int((~ok).sum())
                result[f"series{j + 1:02d}"] = values
            if spec.get("split"):
                group = self.groups.get(spec["split"])
                if where or not group or chart not in ("line", "scatter") or len(group[2]) != n:
                    raise ValueError("Choose a single grouping column or filter by one value.")
                if len(group[1]) * len(ys) > 24:
                    raise ValueError("More than 24 series. Select fewer Y columns or filter rows.")
                separate = {}
                for idx, group_label in enumerate(group[1]):
                    chosen = group[2] == idx
                    for original in result.values():
                        values = {k: v[chosen] for k, v in original.items() if k != "label"}
                        values["label"] = original["label"] + " · " + group_label
                        separate[f"series{len(separate) + 1:02d}"] = values
                info["split"] = group[0]
                result = separate
            message = f"{len(x):,} rows · {len(result)} series"
            if where:
                message += " · " + info["filter"]
            if info.get("split"):
                message += " · grouped by " + info["split"]
            if gap_count:
                message += f" · {gap_count:,} missing coordinate pairs"
            if len(result) > 1:
                # Choose once from the full data. Matplotlib's "best" depends on DPI
                # and can jump between the preview, editor and exported figure.
                series = list(result.values())
                windows = []
                for row in series:
                    keep = valid(row["x"]) & valid(row["y"])
                    take = np.flatnonzero(keep)
                    take = take[:: max(1, len(take) // 2000)]
                    if len(take):
                        windows.append(np.column_stack([row[k][take] for k in ("x", "y")]))
                if windows:
                    xy = np.asarray(np.concatenate(windows), dtype=float)
                    spread = np.ptp(xy, axis=0)
                    px, py = ((xy - xy.min(axis=0)) / np.where(spread, spread, 1)).T
                    h = min(0.7, 0.1 + 0.06 * len(result))
                    corners = {
                        "upper right": (px > 0.6) & (py > 1 - h),
                        "upper left": (px < 0.4) & (py > 1 - h),
                        "lower right": (px > 0.6) & (py < h),
                        "lower left": (px < 0.4) & (py < h),
                    }
                    info["legend"] = min(corners, key=lambda name: int(corners[name].sum()))
        if (
            sum(
                a.nbytes
                for row in result.values()
                for a in row.values()
                if isinstance(a, np.ndarray)
            )
            > MAX_BYTES
        ):
            raise ValueError("Selected series exceed 512 MiB. Choose fewer columns.")
        return result, info, message
