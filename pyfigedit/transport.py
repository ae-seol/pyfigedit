"""Freeze the results of trusted plotting code into one renderer and a SQLite file.

The capture boundary is the Matplotlib artist tree after the analysis has run.
The database contains plotted values, never a pickle, callback or Python expression.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sqlite3
import tempfile
from contextlib import closing
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import NamedTuple
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import numpy as np

from .presentation import LAYOUT_FIELDS, ViewLiterals, layout_number, source_dpi
from .workspace import MAX_BYTES, MAX_TEXT

_HEADER = '''def make_figure(database="results.sqlite"):
    """Plot saved results. Choose another database with the same panel and series keys."""
    import json
    import sqlite3
    from contextlib import closing
    from io import BytesIO
    from pathlib import Path

    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib import colors
    from matplotlib.collections import LineCollection, PolyCollection
    from matplotlib.patches import Rectangle

    def load_panel(db, panel, expected):
        metadata = db.execute(
            "SELECT series, gid, kind, x_unit, y_unit FROM series_info WHERE panel=?",
            (panel,),
        ).fetchall()
        identity = {key: (gid, kind, x_unit, y_unit) for key, gid, kind, x_unit, y_unit in metadata}
        for key, contract in expected.items():
            if identity.get(key) != contract:
                raise ValueError(f"Missing series, different type or units in {panel} / {key}")
        rows = db.execute(
            "SELECT series, field, data, mask, dtype, shape FROM results WHERE panel = ? ORDER BY series, field",
            (panel,),
        )
        series = {}
        for key, field, blob, mask, dtype, shape in rows:
            if key not in expected:
                continue
            value = np.load(BytesIO(blob), allow_pickle=False)
            if str(value.dtype) != dtype or list(value.shape) != json.loads(shape):
                raise ValueError(f"Invalid column metadata in {panel} / {key} / {field}")
            if mask is not None:
                mask = np.load(BytesIO(mask), allow_pickle=False)
                if mask.shape != value.shape or mask.dtype != bool:
                    raise ValueError(f"Invalid mask in {panel} / {key} / {field}")
                value = np.ma.array(value, mask=mask)
            series.setdefault(key, {})[field] = value
        return series

    uri = Path(database).expanduser().resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
'''


@lru_cache(maxsize=128)
def _vector_layout(dtype, length):
    """Cache only the standard NumPy header, never a measurement."""
    with BytesIO() as stream:
        np.lib.format.write_array_header_1_0(
            stream, {"descr": dtype.str, "fortran_order": False, "shape": (length,)}
        )
        return str(dtype), json.dumps((length,)), stream.getvalue()


def _small_vector(array):
    return (type(array) is np.ndarray and array.ndim == 1 and array.size <= 4096
            and array.dtype.kind in "biufc" and array.dtype.metadata is None)


def _blob(array):
    if _small_vector(array):
        return _vector_layout(array.dtype, array.size)[2] + array.tobytes()
    with BytesIO() as stream:
        np.save(stream, array, allow_pickle=False)
        return stream.getvalue()


_DENSE_READER = '''    from matplotlib.lines import Line2D
    from functools import lru_cache

    @lru_cache(maxsize=128)
    def column_layout(dtype, shape):
        return str(dtype), json.dumps(shape)

    def matches(value, dtype, shape):
        name, dimensions = column_layout(value.dtype, value.shape)
        return name == dtype and (dimensions == shape or list(value.shape) == json.loads(shape))

    headers = {}

    def read_column(blob):
        # Match the complete, canonical NumPy header AND exact byte count.
        # Different numeric types can have the same vector length and size.
        key = len(blob), blob[:128]
        dtype = headers.get(key)
        if dtype is not None:
            return np.frombuffer(blob, dtype=dtype, offset=128).copy()
        value = np.load(BytesIO(blob), allow_pickle=False)
        if (len(headers) < 32 and value.ndim == 1 and len(blob) == 128 + value.nbytes
                and value.size <= 4096 and value.dtype.kind in "biufc"):
            with BytesIO() as canonical:
                np.save(canonical, value, allow_pickle=False)
                if canonical.getvalue() == blob:
                    headers[key] = value.dtype
        return value

'''


_INSERT_RESULT = "INSERT INTO results VALUES(?,?,?,?,?,?,?)"
_INSERT_SERIES = "INSERT INTO series_info VALUES(?,?,?,?,?,?,?)"


def _result_rows(panel, key, columns):
    for field, value in columns.items():
        array = np.asanyarray(value)
        if _small_vector(array):
            dtype, shape, header = _vector_layout(array.dtype, array.size)
            yield panel, key, field, dtype, shape, header + array.tobytes(), None
            continue
        if array.dtype.hasobject:
            raise ValueError(
                f"{panel}/{key}/{field} contains Python objects. Supply numeric or string arrays."
            )
        mask = _blob(np.ma.getmaskarray(array)) if np.ma.is_masked(array) else None
        yield (panel, key, field, str(array.dtype), json.dumps(array.shape),
               _blob(np.ma.getdata(array)), mask)


def _put(db, panel, key, **columns):
    db.executemany(_INSERT_RESULT, _result_rows(panel, key, columns))


class _Line(NamedTuple):
    key: str
    kind: str
    label: str
    gid: object
    columns: dict
    style: str


def _json_list(values):
    serialized = json.dumps(values, ensure_ascii=False, separators=(",", ":"))
    return f"json.loads({serialized!r})"


_LINE_SCALARS = {bool, float, int, str, type(None)}


def _line_style(cache, transform, options):
    """Format shared scalar options once. Keep arbitrary markers on the literal path."""
    values = tuple(options.values())
    kinds = tuple(map(type, values))
    if set(kinds) <= _LINE_SCALARS or all(
            t in _LINE_SCALARS or t is tuple and all(type(c) in (float, int) for c in v)
            for t, v in zip(kinds, values)):
        key = transform, kinds, values
        if key in cache:
            return cache[key]
        if len(cache) < 256:
            cache[key] = transform + _kw(**options)
            return cache[key]
    return transform + _kw(**options)


def _store_lines(db, panel, units, lines, index, emit):
    """Write a panel in draw order, streaming one result BLOB at a time."""
    db.executemany(_INSERT_SERIES, (
        (panel, line.key, line.key, line.kind,
         "" if line.label.startswith("_") else line.label, *units) for line in lines
    ))
    db.executemany(_INSERT_RESULT, (
        row for line in lines for row in _result_rows(panel, line.key, line.columns)
    ))
    keys = f"keys_{index}"
    if all(line.gid == line.key for line in lines):
        pairs = f"[(key, key) for key in {keys}]"
    elif all(line.gid is None for line in lines):
        pairs = f"[(key, None) for key in {keys}]"
    else:
        ids = [line.gid for line in lines]
        values = _json_list(ids) if all(g is None or type(g) is str for g in ids) else _lit(ids)
        pairs = f"list(zip({keys}, {values}, strict=True))"
    labels = [line.label if line.label != f"_child{i}" else None for i, line in enumerate(lines)]
    label_arg = f"labels={_json_list(labels)}, " if any(labels) else ""

    # Keep even interleaved color cycles in their original drawing order.
    palette = {}
    order = [palette.setdefault(line.style, len(palette)) for line in lines]
    if len(palette) == 1:
        style = lines[0].style
    else:
        emit("styles = [")
        for options in palette:
            emit(f"    dict({options}),")
        emit("]")
        emit(f"order = {_json_list(order)}")
        style = "styles=styles, order=order"
    emit(f"draw_lines(ax, data, {pairs}, {label_arg}{style})")
    return [line.key for line in lines]


def _schema(db):
    db.execute("CREATE TABLE panels(panel TEXT PRIMARY KEY, title TEXT, xlabel TEXT, ylabel TEXT)")
    db.execute(
        "CREATE TABLE series_info(panel TEXT REFERENCES panels, series TEXT, gid TEXT UNIQUE, "
        "kind TEXT, label TEXT, x_unit TEXT, y_unit TEXT, PRIMARY KEY(panel,series))"
    )
    db.execute(
        "CREATE TABLE results(panel TEXT REFERENCES panels, series TEXT, field TEXT, "
        "dtype TEXT, shape TEXT, data BLOB NOT NULL, mask BLOB, PRIMARY KEY(panel,series,field))"
    )


def save_results(path, panels):
    """For custom adapters. Input is {panel: {series: {field: final_array}}}."""
    path = Path(path)
    with path.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(path)) as db:
            _schema(db)
            for panel, series in panels.items():
                db.execute("INSERT INTO panels VALUES(?,?,?,?)", (panel, "", "", ""))
                for name, values in series.items():
                    gid = f"{panel}.{name}"
                    db.execute(
                        "INSERT INTO series_info VALUES(?,?,?,?,?,?,?)",
                        (
                            panel,
                            name,
                            gid,
                            "results",
                            name,
                            str(values.get("x_unit", "")),
                            str(values.get("y_unit", "")),
                        ),
                    )
                    _put(db, panel, name, **values)
            db.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return path


def _lit(value, *, layout=False):
    if isinstance(value, (np.generic, np.ndarray)):
        value = value.tolist()
    if isinstance(value, tuple):
        items = ", ".join(_lit(v, layout=layout) for v in value)
        return "(" + items + ("," if len(value) == 1 else "") + ")"
    if isinstance(value, list):
        return "[" + ", ".join(_lit(v, layout=layout) for v in value) + "]"
    if isinstance(value, float) and not np.isfinite(value):
        return "np." + str(value) if value >= 0 or np.isnan(value) else "-np.inf"
    if not isinstance(value, (float, int, str, bool, type(None))):
        raise ValueError(f"Unsupported style value {type(value).__name__}. Use a custom adapter.")
    return repr(layout_number(value) if layout else value)


_STYLE_OPTIONS = (LAYOUT_FIELDS - {"x", "y", "w", "h", "width", "height", "ratio"}) | {
    "figsize", "bbox_to_anchor", "loc", "labelrotation", "grid_linewidth",
}


def _color_literal(value, alpha=None):
    """Use short hex for an exact 8-bit color. Never quantize a custom channel."""
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, (list, tuple)) and len(value) in (3, 4):
        channels = value
        if len(value) == 4 and isinstance(value[3], (float, int)) and (
            value[3] == 1 or isinstance(alpha, (float, int)) and value[3] == alpha
        ):
            channels = value[:3]
        if all(isinstance(c, (int, float)) and 0 <= c <= 1 and round(c * 255) / 255 == c
               for c in channels):
            return repr("#" + "".join(f"{round(c * 255):02x}" for c in channels))
    return _lit(value)


def _kw(*, _view=None, **props):
    def literal(key, value):
        if key in ("facecolor", "edgecolor"):
            return _color_literal(value, props.get("alpha"))
        if _view is not None and key in ("loc", "bbox_to_anchor") and isinstance(value, tuple):
            return _view(value, "legend")
        return _lit(value, layout=key in _STYLE_OPTIONS)

    return ", ".join(k + "=" + literal(k, v) for k, v in props.items() if v is not None)


def _patch_color(patch, part):
    # An alpha edit overrides a transparent RGBA tuple, but never the color 'none'.
    original = getattr(patch, "_original_" + part + "color", None)
    rgba = getattr(patch, "get_" + part + "color")()
    if (isinstance(original, str) and original.lower() == "none") or (
        original is None and rgba[-1] == 0 and patch.get_alpha() != 0
    ):
        return "none"
    return rgba


def _font(text):
    import matplotlib as mpl

    return dict(
        fontsize=text.get_fontsize(),
        family=text.get_fontfamily(),
        weight=text.get_weight(),
        style=text.get_fontstyle(),
        color=text.get_color(),
        alpha=text.get_alpha(),
        visible=False if not text.get_visible() else None,
        rotation=text.get_rotation(),
        math_fontfamily=text.get_math_fontfamily(),
        usetex=bool(text.get_usetex())
        if text.get_usetex() or mpl.rcParams["text.usetex"]
        else None,
    )


def _tex_settings(fig):
    """Keep the TeX configuration used to measure and draw a TeX plot."""
    import matplotlib as mpl
    from matplotlib.text import Text

    texts = [item for item in fig.findobj(Text) if item.get_text() and item.get_visible()]
    if not texts or not any(item.get_usetex() for item in texts):
        return {}
    return {
        "text.usetex": bool(mpl.rcParams["text.usetex"])
        or all(item.get_usetex() for item in texts),
        "text.latex.preamble": mpl.rcParams["text.latex.preamble"],
        "font.family": list(mpl.rcParams["font.family"]),
        "font.size": float(mpl.rcParams["font.size"]),
    }


def _number_format(formatter):
    """Recognize a literal numeric str.format(x) without serializing a callback."""
    from types import FunctionType
    from matplotlib.ticker import FuncFormatter

    if not isinstance(formatter, FuncFormatter) or type(formatter.func) is not FunctionType:
        return None
    func = formatter.func.__code__
    pattern = (lambda x, pos: "{:,.0f}".format(x)).__code__
    if (func.co_code != pattern.co_code or func.co_names != pattern.co_names
            or func.co_argcount != 2 or len(func.co_consts) != 2):
        return None
    template = func.co_consts[1]
    if isinstance(template, str) and re.fullmatch(r"\{:[,]?\.\d{1,2}[efg%]\}", template):
        return template
    return None


def _ticker_format(formatter):
    """Rebuild standard unit-bearing formatters so zooming still updates labels."""
    from matplotlib import ticker

    if type(formatter) is ticker.PercentFormatter:
        # Keep the raw symbol, including None. The public property escapes
        # LaTeX characters at draw time and would escape them a second time.
        return (
            f"mticker.PercentFormatter(xmax={_lit(formatter.xmax)}, "
            f"decimals={_lit(formatter.decimals)}, symbol={_lit(formatter._symbol)}, "
            f"is_latex={_lit(formatter._is_latex)})"
        )
    if type(formatter) in (ticker.StrMethodFormatter, ticker.FormatStrFormatter):
        return f"mticker.{type(formatter).__name__}({_lit(formatter.fmt)})"
    return None


def _scale_options(axis):
    """Preserve the transform at and beyond the data domain as well as inside it."""
    scale = axis.get_scale()
    t = axis.get_transform()
    if scale == "log":
        return ", " + _kw(base=t.base, nonpositive="clip" if t._clip else "mask")
    if scale == "logit":
        return ", " + _kw(nonpositive="clip" if t._clip else "mask")
    if scale == "symlog":
        return ", " + _kw(base=t.base, linthresh=t.linthresh, linscale=t.linscale)
    if scale == "asinh":
        return ", " + _kw(linear_width=t.linear_width)
    raise ValueError(f"Port the {scale} axis explicitly to preserve its transform.")


def _text_box(text):
    """Serialize native annotation frames as literals, without user callables."""
    from matplotlib.patches import BoxStyle

    patch = text.get_bbox_patch()
    if patch is None:
        return ""
    style = patch.get_boxstyle()
    key = next((k for k, cls in BoxStyle.get_styles().items() if type(style) is cls), None)
    if key is None:
        raise ValueError("Custom text box style needs a drawing adapter.")
    spec = key + "".join(
        f",{k}={v}" for k, v in vars(style).items() if isinstance(v, (float, int))
    )
    fields = _kw(
        boxstyle=spec, facecolor=_patch_color(patch, "face"), edgecolor=_patch_color(patch, "edge"),
        linewidth=patch.get_linewidth(), linestyle=patch.get_linestyle(), alpha=patch.get_alpha(),
        hatch=patch.get_hatch(), fill=patch.get_fill(),
    )
    return f", bbox=dict({fields})"


def _text(text, owner, name, transform, view):
    from matplotlib.text import Annotation

    if isinstance(text, Annotation):
        if not isinstance(text.xycoords, str) or not isinstance(text.anncoords, str):
            raise ValueError(
                "Custom annotation transform. Port this annotation in a drawing adapter."
            )
        options = _kw(
            xy=text.xy,
            xytext=text.get_position(),
            xycoords=text.xycoords,
            textcoords=text.anncoords,
            **_font(text),
            ha=text.get_ha(),
            va=text.get_va(),
            gid=name,
        )
        if text.arrowprops:
            # Copy literal options only. Patch callbacks cannot be transferred.
            if not all(isinstance(v, (str, int, float, bool)) for v in text.arrowprops.values()):
                raise ValueError(
                    "Complex annotation arrow. Port this annotation in a drawing adapter."
                )
            options += ", arrowprops=" + repr(dict(text.arrowprops))
        return f"{owner}.annotate({text.get_text()!r}, {options}{_text_box(text)})"
    options = _kw(
        **_font(text), ha=text.get_ha(), va=text.get_va(), gid=name, zorder=text.get_zorder()
    )
    position = (view(text.get_position(), "text") if transform in ("fig.transFigure", "ax.transAxes")
                else _lit(text.get_position()))
    return f"{owner}.text(*{position}, {text.get_text()!r}, transform={transform}, {options}{_text_box(text)})"


def _palette(obj, columns):
    """Keep custom colors and overrides on built-in maps in numeric storage."""
    from matplotlib import colormaps

    cmap = obj.get_cmap()
    if cmap.name in colormaps and cmap == colormaps[cmap.name]:
        return repr(cmap.name)
    if not 1 <= cmap.N <= 65536:
        raise ValueError("Use a color lookup table with 1 to 65,536 entries.")
    columns["palette"] = np.vstack(
        [cmap(np.arange(cmap.N)), cmap.get_bad(), cmap.get_under(), cmap.get_over()]
    )
    return (
        f"colors.ListedColormap(s['palette'][:-3], name={cmap.name!r}).with_extremes("
        "bad=s['palette'][-3], under=s['palette'][-2], over=s['palette'][-1])"
    )


def _norm(obj):
    from matplotlib import colors

    norm = obj.norm
    options = dict(vmin=norm.vmin, vmax=norm.vmax)
    if type(norm) is colors.SymLogNorm:
        options.update(
            linthresh=norm.linthresh, base=norm._scale.base, linscale=norm._scale.linscale
        )
    elif type(norm) is colors.PowerNorm:
        options.update(gamma=norm.gamma)
    elif type(norm) is colors.BoundaryNorm:
        options = dict(
            boundaries=norm.boundaries, ncolors=norm.Ncmap, clip=norm.clip, extend=norm.extend
        )
    elif type(norm) is colors.TwoSlopeNorm:
        options["vcenter"] = norm.vcenter
    elif type(norm) not in (colors.Normalize, colors.LogNorm):
        raise ValueError(
            f"Custom color normalization {type(norm).__name__} needs a drawing adapter."
        )
    if norm.clip and type(norm) in (
        colors.Normalize, colors.LogNorm, colors.SymLogNorm, colors.PowerNorm
    ):
        options["clip"] = True
    return f"colors.{type(norm).__name__}({_kw(**options)})"


def _artist_style(obj):
    label = obj.get_label()
    return dict(
        label=label if isinstance(label, str) and not label.startswith("_") else None,
        zorder=obj.get_zorder(),
        alpha=obj.get_alpha(),
        visible=obj.get_visible(),
        rasterized=obj.get_rasterized(),
    )


def _arrow_options(obj, ax, key):
    """Rebuild a data-space arrow from its endpoints, never its DPI-dependent outline."""
    from matplotlib.patches import ArrowStyle, ConnectionStyle, FancyArrowPatch

    style = obj.get_arrowstyle()
    connector = obj.get_connectionstyle()
    arrows = {
        ArrowStyle.CurveB: "->", ArrowStyle.CurveA: "<-", ArrowStyle.CurveAB: "<->",
        ArrowStyle.CurveFilledB: "-|>", ArrowStyle.CurveFilledA: "<|-",
        ArrowStyle.CurveFilledAB: "<|-|>",
    }
    if (
        type(obj) is not FancyArrowPatch
        or obj.get_data_transform() != ax.transData
        or getattr(obj, "_posA_posB", None) is None
        or obj.patchA is not None or obj.patchB is not None or obj.get_clip_path() is not None
        or type(connector) is not ConnectionStyle.Arc3
        or type(style) not in arrows
    ):
        raise ValueError(f"Use a drawing adapter for this FancyArrowPatch on {key}.")
    return dict(
        arrowstyle=(f"{arrows[type(style)]},head_length={float(style.head_length)},"
                    f"head_width={float(style.head_width)}"),
        connectionstyle=f"arc3,rad={float(connector.rad)}",
        shrinkA=obj.shrinkA, shrinkB=obj.shrinkB,
        mutation_scale=obj.get_mutation_scale(), mutation_aspect=obj.get_mutation_aspect(),
        facecolor=_patch_color(obj, "face"), edgecolor=_patch_color(obj, "edge"),
        linewidth=obj.get_linewidth(), linestyle=obj.get_linestyle(), fill=obj.get_fill(),
        capstyle=obj.get_capstyle(), joinstyle=obj.get_joinstyle(),
        hatch=obj.get_hatch(), clip_on=obj.get_clip_on(),
    )


def _band(obj):
    # Recover y1/y2 only for the canonical Matplotlib topology. The two
    # curves can cross. Keep their input order instead of guessing a bound.
    if getattr(obj, "t_direction", None) != "x" or len(obj.get_paths()) != 1:
        return None
    v = obj.get_paths()[0].vertices
    n = (len(v) - 3) // 2
    if n <= 0 or 2 * n + 3 != len(v):
        return None
    a, b = v[1 : n + 1], v[n + 2 : -1][::-1]
    if not (
        np.array_equal(a[:, 0], b[:, 0])
        and np.array_equal(v[0], b[0])
        and np.array_equal(v[n + 1], b[-1])
        and np.array_equal(v[-1], b[0])
    ):
        return None
    return {"x": a[:, 0], "y1": a[:, 1], "y2": b[:, 1]}


def _label_tag(label):
    return re.sub(r"[^a-zA-Z0-9_]+", "_", label).strip("_")[:54]


def _series_id(obj, name, label, collisions=()):
    """Do not silently reassign anonymous or duplicate series by insertion position."""
    import hashlib

    if label:
        tag = _label_tag(label)
        # A sign, non-Latin text or a truncated suffix can be the only
        # difference between labels. Never number such keys by draw order.
        if tag in collisions:
            suffix = hashlib.sha256(label.encode("utf-8", "surrogatepass")).hexdigest()[:16]
            return f"{tag or 'series'}_{suffix}"
        if tag:
            return tag
    digest = hashlib.sha256()
    if hasattr(obj, "levels") and hasattr(obj, "filled"):
        from .integrity import contour_geometry

        arrays = contour_geometry(obj).values()
    elif hasattr(obj, "get_xydata"):
        arrays = [obj.get_xydata()]
    elif hasattr(obj, "get_array"):
        arrays = [obj.get_array()]
        if hasattr(obj, "get_offsets"):
            arrays.append(obj.get_offsets())
        if hasattr(obj, "get_paths") and obj.get_array() is None:
            from .segments import segment_array

            block = segment_array(obj)
            if block is not None:
                arrays.append(block)
            else:
                arrays.extend(p.vertices for p in obj.get_paths())
    elif hasattr(obj, "patches"):
        arrays = [[(*p.get_xy(), p.get_width(), p.get_height()) for p in obj.patches]]
    elif getattr(obj, "_posA_posB", None) is not None:
        arrays = [obj._posA_posB]
    elif hasattr(obj, "get_path"):
        arrays = [obj.get_path().vertices]
    else:
        arrays = []
    for values in arrays:
        if values is not None:
            digest.update(np.ascontiguousarray(values).tobytes())
    return (
        ("band" if name == "FillBetweenPolyCollection" else name.lower())
        + "_"
        + digest.hexdigest()[:12]
    )


def _bar_type(cb, axis, emit):
    from matplotlib.ticker import FixedLocator, FixedFormatter, FuncFormatter

    dim = axis.axis_name
    if cb.ax.get_gid():
        emit(f"bar.ax.set_gid({cb.ax.get_gid()!r})")
    emit(f"bar.ax.{dim}axis.set_label_position({axis.get_label_position()!r})")
    emit(f"bar.ax.{dim}axis.labelpad = {_lit(axis.labelpad, layout=True)}")
    where = axis.get_ticks_position()
    if where not in ("default", "unknown"):
        emit(f"bar.ax.{dim}axis.set_ticks_position({where!r})")
    if isinstance(cb.locator, FixedLocator):
        tick_values = cb.get_ticks()
        labels = ""
        if isinstance(axis.get_major_formatter(), (FixedFormatter, FuncFormatter)):
            text = axis.get_major_formatter().format_ticks(tick_values)
            labels = f", labels={text!r}"
        emit(f"bar.set_ticks({_lit(tick_values)}{labels})")
    formatter = _ticker_format(axis.get_major_formatter())
    if formatter:
        emit("from matplotlib import ticker as mticker")
        emit(f"bar.formatter = {formatter}")
    ticks = axis.get_major_ticks()
    if ticks:
        tick = ticks[0]
        text = tick.label1 if tick.label1.get_visible() else tick.label2
        options = _kw(
            labelsize=text.get_fontsize(),
            labelcolor=text.get_color(),
            pad=tick.get_pad(),
            width=tick.tick1line.get_markeredgewidth(),
            length=tick.tick1line.get_markersize(),
        )
        emit(f"bar.ax.tick_params({options})")
        emit(f"bar.outline.set_linewidth({float(cb.outline.get_linewidth())!r})")


def _collection_scale(obj, norms, palette, emit):
    ident = id(obj.norm)
    if ident not in norms:
        norms[ident] = f"norm_{len(norms) + 1}"
        emit(f"{norms[ident]} = {_norm(obj)}")
    return f", cmap={_palette(obj, palette)}, norm={norms[ident]}"


def _attached_colorbar(obj, ref, emit, view):
    cb = getattr(obj, "colorbar", None)
    if cb is None:
        return
    cax = cb.ax
    axis = cax.yaxis if cb.orientation == "vertical" else cax.xaxis
    emit(
        f"bar = fig.colorbar({ref}, cax=fig.add_axes({view(cax.get_position().bounds)}), orientation={cb.orientation!r})"
    )
    emit(f"bar.set_label({axis.label.get_text()!r}, {_kw(**_font(axis.label))})")
    _bar_type(cb, axis, emit)


def _contour_artist(obj, ref, gid, options, emit, save, norms, view):
    """Recreate a native contour set from the final paths, without interpolating a grid."""
    import matplotlib as mpl
    from .integrity import contour_geometry

    is_3d = obj.axes.name == "3d"
    if not is_3d and obj.get_transform() != obj.axes.transData:
        raise ValueError("Custom contour transforms need a drawing adapter.")
    columns = contour_geometry(obj)
    if hasattr(obj, "_pfe_level_grid"):
        columns.update(zip(("grid_x","grid_y","grid_z"), obj._pfe_level_grid))
    # ContourSet in 3.10 ignores several Collection constructor keywords.
    # Apply those properties with public setters after construction.
    style = {key: options.pop(key) for key in ("visible", "rasterized", "label")}
    style["gid"] = gid
    colors = obj.colors
    scale = ""
    if colors is not None:
        options["colors"] = mpl.colors.to_rgba_array(colors).tolist()
    else:
        scale = ", cmap=" + _palette(obj, columns)
        ident = id(obj.norm)
        if ident not in norms:
            norms[ident] = f"norm_{len(norms) + 1}"
            emit(f"{norms[ident]} = {_norm(obj)}")
        scale += f", norm={norms[ident]}"
    save(**columns)
    options.update(
        filled=bool(obj.filled),
        extend=obj.extend,
        hatches=obj.hatches,
        antialiased=obj.get_antialiased().tolist(),
    )
    emit("from matplotlib.contour import ContourSet")
    emit("from matplotlib.path import Path as ContourPath")
    emit("counts = s['sizes']")
    emit("points = s['vertices']")
    emit("if (counts.ndim != 1 or counts.dtype.kind not in 'iu' or np.any(counts < 0)")
    emit("        or len(counts) != len(s['coded']) or counts.sum() != len(points)")
    emit("        or len(s['codes']) != len(points) or s['levels'].ndim != 1")
    emit(f"        or points.shape != (len(points), {3 if is_3d else 2})):")
    emit("    raise ValueError('Invalid contour paths')")
    emit("cuts = np.cumsum(counts)[:-1]")
    emit(
        "parts = list(zip(np.split(points, cuts), np.split(s['codes'], cuts), s['coded'], strict=True))"
    )
    emit("paths = [ContourPath(v[:, :2], c if coded else None) for v, c, coded in parts]")
    emit(f"nlevels = len(s['levels']) - {int(obj.filled)}")
    # ContourSet requires base-level segments for its initial bounds. Extended
    # fills can have two additional bands, and some levels may have no islands.
    emit("segments = [[path.vertices] for path in paths[:nlevels]]")
    emit("if not any(len(seg[0]) for seg in segments):")
    emit("    segments = [[np.zeros((1, 2))] for _ in range(nlevels)]")
    emit(f"{ref} = ContourSet(ax, s['levels'], segments, {_kw(**options)}{scale})")
    emit(f"{ref}.set({_kw(**style)})")
    emit(f"{ref}.set_paths(paths)")
    if hasattr(obj, "_pfe_level_grid"):
        emit(f"{ref}._pfe_level_grid = (s['grid_x'],s['grid_y'],s['grid_z'])")
    emit(f"{ref}.set_linewidths({_lit(obj.get_linewidths())})")
    emit(f"{ref}.set_linestyles({_lit(obj._us_linestyles)})")
    if is_3d:
        emit("from mpl_toolkits.mplot3d import art3d")
        emit(
            f"art3d.collection_2d_to_3d({ref}, axlim_clip={bool(getattr(obj, '_axlim_clip', False))})"
        )
        emit(f"{ref}._3dverts_codes = [(v, c if coded else None) for v, c, coded in parts]")
    if getattr(obj, "colorbar", None) is not None:
        cb = obj.colorbar
        cax = cb.ax
        axis = cax.yaxis if cb.orientation == "vertical" else cax.xaxis
        bounds = list(cax.get_position().bounds)
        if cb.extend != "neither":
            # get_position() excludes triangular extensions. Restore their space
            # before the colorbar locator applies its own shrink a second time.
            low, high = cb._proportional_y()[1]
            low = low if cb._extend_lower() else 0
            high = high if cb._extend_upper() else 0
            dim = int(cb.orientation == "vertical")
            bounds[dim] -= low * bounds[dim + 2]
            bounds[dim + 2] *= 1 + low + high
        bar_options = _kw(
            orientation=cb.orientation,
            spacing=cb.spacing,
            drawedges=cb.drawedges,
            extendfrac=cb.extendfrac,
            extendrect=cb.extendrect,
        )
        emit(f"bar = fig.colorbar({ref}, cax=fig.add_axes({view(bounds)}), {bar_options})")
        emit(f"bar.set_label({axis.label.get_text()!r}, {_kw(**_font(axis.label))})")
        _bar_type(cb, axis, emit)


def _line_pattern(line):
    """get_linestyle collapses custom dashes to '--'. Keep their unscaled lengths."""
    style = line.get_linestyle()
    if style == "--":
        offset, dashes = line._unscaled_dash_pattern
        if dashes is not None:
            return offset, tuple(dashes)
    return style


def _marker_style(obj):
    # getters resolve "auto" against the old line color. Preserve that link
    # so that later color changes also reach the face, border and legend.
    def color(key):
        value = getattr(obj, "_" + key, None)
        if isinstance(value, str) and value.lower() == "auto":
            if key == "markeredgecolor":
                import matplotlib as mpl

                if mpl.rcParams["_internal.classic_mode"]:
                    return obj.get_markeredgecolor()
            return "auto"
        return getattr(obj, "get_" + key)()

    every = obj.get_markevery()
    if isinstance(every, slice):
        every = list(range(len(obj.get_xdata())))[every]
    return dict(
        markersize=obj.get_markersize(),
        markeredgewidth=obj.get_markeredgewidth(),
        markeredgecolor=color("markeredgecolor"),
        markerfacecolor=color("markerfacecolor"),
        fillstyle=obj.get_fillstyle(),
        markevery=every,
    )


def _spatial_artist(obj, ref, gid, options, emit, save, view):
    """Capture true vertices, never the view-dependent XY drawing paths."""
    from .integrity import geometry_3d
    from mpl_toolkits.mplot3d.art3d import (
        Line3D,
        Path3DCollection,
        Poly3DCollection,
        Line3DCollection,
    )

    values = geometry_3d(obj)
    options["axlim_clip"] = bool(getattr(obj, "_axlim_clip", False))
    if values is None:
        raise ValueError(f"{type(obj).__name__} needs a custom 3D adapter.")
    if isinstance(obj, Line3DCollection) and hasattr(obj, "_pfe_vectors"):
        xyz, uvw, spec = obj._pfe_vectors
        save(origins=xyz, vectors=uvw, edge=obj.get_edgecolors(), width=obj.get_linewidths())
        props = _kw(**options, gid=gid, **spec, linestyles=obj._us_linestyles)
        emit(f"{ref} = ax.quiver(*s['origins'].T, *s['vectors'].T, colors=s['edge'], linewidths=s['width'], {props})")
        emit(f"{ref}._pfe_vectors = (s['origins'], s['vectors'], {spec!r})")
        return
    if isinstance(obj, Line3D):
        save(x=values[0], y=values[1], z=values[2])
        props = _kw(
            **options,
            gid=gid,
            color=obj.get_color(),
            linestyle=_line_pattern(obj),
            linewidth=obj.get_linewidth(),
            marker=obj.get_marker(),
            **_marker_style(obj),
        )
        emit(f"{ref}, = ax.plot(s['x'],s['y'],s['z'],{props})")
        return
    array = obj.get_array()
    palette = {}
    scale = f", cmap={_palette(obj, palette)}, norm={_norm(obj)}" if array is not None else ""
    if isinstance(obj, Path3DCollection):
        path = obj.get_paths()[0]
        edge = obj._original_edgecolor
        if not isinstance(edge, str):
            edge = obj._edgecolors
        save(
            x=values[0],
            y=values[1],
            z=values[2],
            **palette,
            sizes=obj._sizes3d,
            marker=path.vertices,
            widths=obj._linewidths3d,
            colors=array if array is not None else obj._facecolors,
            **({"codes": path.codes} if path.codes is not None else {}),
        )
        props = _kw(**options, gid=gid, edgecolors=edge, depthshade=obj.get_depthshade())
        emit("from matplotlib.path import Path as MarkerPath")
        emit("marker = MarkerPath(s['marker'], s.get('codes'))")
        emit(
            f"{ref}=ax.scatter(s['x'],s['y'],s['z'],s=s['sizes'],c=s['colors'],marker=marker,"
            f"linewidths=s['widths'],{props}{scale})"
        )
    elif isinstance(obj, (Poly3DCollection, Line3DCollection)):
        poly = isinstance(obj, Poly3DCollection)
        parts = values[1:]
        if not parts:
            raise ValueError("Empty 3D collection.")
        columns = {
            "vertices": np.concatenate(parts),
            "sizes": [len(chunk) for chunk in parts],
            "edge": obj._edgecolor3d if poly else obj.get_edgecolor(),
            "width": obj.get_linewidths(),
        }
        if array is not None:
            columns["values"] = array
        elif poly:
            columns["face"] = obj._facecolor3d
        save(**columns, **palette)
        kind = "Poly3DCollection" if poly else "Line3DCollection"
        emit(f"from mpl_toolkits.mplot3d.art3d import {kind}")
        # Lists of polygons are padded into a float64 array by Matplotlib.
        # Preserve the original vertex dtype and avoid allocating a Python
        # object for every face when the mesh is regular.
        emit("sizes = s['sizes']")
        emit("if len(sizes) and np.all(sizes == sizes[0]) and sizes[0] > 0:")
        emit("    pieces = s['vertices'].reshape(len(sizes), int(sizes[0]), 3)")
        emit("else:")
        emit("    pieces = np.split(s['vertices'], np.cumsum(sizes)[:-1])")
        suffix = ", facecolors=s['face']" if "face" in columns else ""
        props = _kw(**options, gid=gid, antialiaseds=obj.get_antialiased())
        emit(
            f"{ref}={kind}(pieces,edgecolors=s['edge'],linewidths=s['width'],{props}{scale}{suffix})"
        )
        if array is not None:
            emit(f"{ref}.set_array(s['values'])")
        emit(f"ax.add_collection3d({ref},autolim=False)")
    else:
        raise ValueError(f"Use an adapter for {type(obj).__name__}.")
    if getattr(obj, "colorbar", None) is not None:
        cb = obj.colorbar
        cax = cb.ax
        axis = cax.yaxis if cb.orientation == "vertical" else cax.xaxis
        emit(
            f"bar=fig.colorbar({ref},cax=fig.add_axes({view(cax.get_position().bounds)}),orientation={cb.orientation!r})"
        )
        emit(f"bar.set_label({axis.label.get_text()!r}, {_kw(**_font(axis.label))})")
        _bar_type(cb, axis, emit)


def _minor_ticks(axis, dim, emit):
    """Keep minor marks responsive to edited limits, including minorticks_on()."""
    from matplotlib import ticker

    locator = axis.get_minor_locator()
    if isinstance(locator, ticker.AutoMinorLocator):
        divisions = getattr(locator, "ndivs", None)
        arg = "" if divisions is None else _lit(divisions)
        expression = f"AutoMinorLocator({arg})"
    elif isinstance(locator, ticker.MultipleLocator):
        expression = f"MultipleLocator({_lit(locator._edge.step)}, offset={_lit(locator._offset)})"
    elif isinstance(locator, ticker.FixedLocator):
        expression = f"FixedLocator({_lit(locator.locs)})"
    elif isinstance(locator, ticker.LogLocator):
        expression = f"LogLocator(base={_lit(locator._base)}, subs={_lit(locator._subs)})"
    elif isinstance(locator, ticker.NullLocator) and axis.get_scale() == "log":
        expression = "NullLocator()"
    else:
        return
    emit("from matplotlib import ticker as mticker")
    emit(f"ax.{dim}axis.set_minor_locator(mticker.{expression})")
    formatter = _ticker_format(axis.get_minor_formatter())
    if formatter:
        emit(f"ax.{dim}axis.set_minor_formatter({formatter})")
    elif isinstance(axis.get_minor_formatter(), ticker.NullFormatter) and axis.get_scale() == "log":
        emit(f"ax.{dim}axis.set_minor_formatter(mticker.NullFormatter())")
    ticks = axis.get_minor_ticks()
    if not ticks:
        return
    tick = ticks[0]
    first, second = ("bottom", "top") if dim == "x" else ("left", "right")
    sides = {
        first: tick.tick1line.get_visible(),
        second: tick.tick2line.get_visible(),
        "label" + first: tick.label1.get_visible(),
        "label" + second: tick.label2.get_visible(),
    }
    options = _kw(
        length=tick.tick1line.get_markersize(),
        width=tick.tick1line.get_markeredgewidth(),
        color=tick.tick1line.get_color(),
        direction=tick.get_tickdir(),
        pad=tick.get_pad(),
        labelsize=tick.label1.get_fontsize(),
        labelcolor=tick.label1.get_color(),
        labelfontfamily=tick.label1.get_fontfamily(),
        **sides,
    )
    emit(f"ax.tick_params(axis={dim!r}, which='minor', {options})")
    grid = tick.gridline
    if grid.get_visible():
        style = _kw(
            color=grid.get_color(),
            linestyle=grid.get_linestyle(),
            linewidth=grid.get_linewidth(),
            alpha=grid.get_alpha(),
        )
        emit(f"ax.grid(True, which='minor', axis={dim!r}, {style})")


def _secondary_axis(child, emit):
    """Freeze displayed secondary tick coordinates without serializing functions.

    Use the original affine map for linear calibration if it agrees at the
    endpoints, interior samples and tick positions. Nonlinear calibrations and
    transformed locations must stay in the authored function.
    """
    dim = child._orientation
    owner = child._parent
    if child._transform is not None or getattr(owner, f"get_{dim}scale")() != "linear":
        raise ValueError("Custom secondary axis transform. Supply the original calibration.")
    axis = getattr(child, dim + "axis")
    forward, inverse = child._functions
    lo, hi = getattr(owner, f"get_{dim}lim")()
    x = np.linspace(lo, hi, 33)
    y = np.asarray(forward(x.copy()), dtype=float)
    gain = (y[-1] - y[0]) / (hi - lo)
    offset = y[0] - gain * lo
    if not (
        np.isfinite(y).all()
        and gain != 0
        and np.allclose(y, x * gain + offset, rtol=1e-12, atol=1e-13)
        and np.allclose(inverse(y.copy()), x, rtol=1e-12, atol=1e-13)
    ):
        raise ValueError("Nonlinear secondary axis. Supply the original calibration.")
    ticks = axis.get_majorticklocs()
    if not np.allclose(inverse(ticks.copy()), (ticks - offset) / gain, rtol=1e-12, atol=1e-13):
        raise ValueError("Irregular secondary axis ticks. Supply the original calibration.")
    g, b = _lit(gain), _lit(offset)
    emit(
        f"secondary = ax.secondary_{dim}axis({_lit(child._loc)}, "
        f"functions=(lambda v: v*{g}+({b}), lambda v: (v-({b}))/({g})))"
    )
    emit(
        f"secondary.set_{dim}label({axis.label.get_text()!r}, labelpad={_lit(axis.labelpad, layout=True)}, "
        f"{_kw(**_font(axis.label))})"
    )
    emit(f"secondary.set_gid({_lit(child.get_gid())})")
    emit(f"secondary.set_visible({child.get_visible()!r})")
    if len(ticks):
        tick = axis.get_major_ticks()[0]
        label = tick.label1 if tick.label1.get_visible() else tick.label2
        style = _kw(
            labelsize=label.get_fontsize(),
            labelcolor=label.get_color(),
            width=tick.tick1line.get_markeredgewidth(),
            length=tick.tick1line.get_markersize(),
            direction=tick.get_tickdir(),
            labelrotation=label.get_rotation(),
            pad=tick.get_pad(),
        )
        emit(f"secondary.tick_params(axis={dim!r}, {style})")
        if (
            type(axis.get_major_locator()).__name__ != "AutoLocator"
            or type(axis.get_major_formatter()).__name__ != "ScalarFormatter"
        ):
            labels = axis.get_major_formatter().format_ticks(ticks)
            emit(f"secondary.set_{dim}ticks({_lit(ticks)}, labels={labels!r})")
    for side, spine in child.spines.items():
        emit(
            f"secondary.spines[{side!r}].set({_kw(visible=spine.get_visible(), color=spine.get_edgecolor(), linewidth=spine.get_linewidth())})"
        )


def _legend_artwork(legend):
    """Capture explicit legend keys as drawn line/rectangle glyphs, not Python handlers."""
    from matplotlib.collections import LineCollection, PathCollection
    from matplotlib.lines import Line2D
    from matplotlib.offsetbox import DrawingArea
    from matplotlib.patches import Rectangle

    boxes = legend._legend_handle_box.findobj(DrawingArea)
    if len(boxes) != len(legend.get_texts()):
        raise ValueError("Use an adapter for this legend layout.")
    rows = []
    for box in boxes:
        shapes = []
        for obj in box.get_children():
            if isinstance(obj, Line2D):
                x, y = obj.get_data()
                options = _kw(
                    linewidth=obj.get_linewidth(),
                    color=obj.get_color(),
                    linestyle=_line_pattern(obj),
                    marker=obj.get_marker(),
                    markersize=obj.get_markersize(),
                    markerfacecolor=obj.get_markerfacecolor(),
                    markeredgecolor=obj.get_markeredgecolor(),
                    markeredgewidth=obj.get_markeredgewidth(),
                    markevery=obj.get_markevery(),
                    alpha=obj.get_alpha(),
                    visible=obj.get_visible(),
                )
                shapes.append(f"Line2D({_lit(x)}, {_lit(y)}, {options})")
            elif isinstance(obj, PathCollection):
                paths = ", ".join(f"KeyPath({_lit(p.vertices)}, {_lit(p.codes)})" for p in obj.get_paths())
                style = _kw(sizes=obj.get_sizes(), offsets=np.asarray(obj.get_offsets()),
                            facecolors=obj.get_facecolors(),edgecolors=obj.get_edgecolors(),
                            linewidths=obj.get_linewidths(),alpha=obj.get_alpha(),visible=obj.get_visible())
                shapes.append(f"PathCollection([{paths}], {style})")
            elif isinstance(obj, LineCollection):
                style = _kw(colors=obj.get_edgecolors(),linewidths=obj.get_linewidths(),
                            linestyles=obj._us_linestyles,alpha=obj.get_alpha(),visible=obj.get_visible())
                shapes.append(f"LineCollection({_lit(obj.get_segments())}, {style})")
            elif isinstance(obj, Rectangle):
                style = _kw(
                    facecolor=obj.get_facecolor(),
                    edgecolor=obj.get_edgecolor(),
                    hatch=obj.get_hatch(),
                    alpha=obj.get_alpha(),
                    fill=obj.get_fill(),
                    linewidth=obj.get_linewidth(),
                    linestyle=obj.get_linestyle(),
                    visible=obj.get_visible(),
                )
                shapes.append(
                    f"Rectangle({_lit(obj.get_xy())}, {_lit(obj.get_width())}, "
                    f"{_lit(obj.get_height())}, {style})"
                )
            else:
                raise ValueError(f"Use a drawing adapter for a {type(obj).__name__} legend key.")
        if not shapes:
            raise ValueError("Empty custom legend key.")
        rows.append("[" + ", ".join(shapes) + "]")
    return rows


def _restore_legend_artwork(emit, glyphs):
    emit("from matplotlib.lines import Line2D")
    emit("from matplotlib.collections import PathCollection, LineCollection")
    emit("from matplotlib.path import Path as KeyPath")
    emit("from matplotlib.transforms import IdentityTransform")
    emit("from matplotlib.offsetbox import DrawingArea")
    emit("keys = [" + ", ".join(glyphs) + "]")
    emit("boxes = legend._legend_handle_box.findobj(DrawingArea)")
    emit("for i, (box, shapes) in enumerate(zip(boxes, keys, strict=True)):")
    emit("    box._children.clear()")
    emit("    for shape in shapes:")
    emit("        if isinstance(shape, PathCollection):")
    emit("            shape.set_transform(IdentityTransform())")
    emit("            shape.set_offset_transform(box.get_transform())")
    emit("        box.add_artist(shape)")
    emit("    legend.legend_handles[i] = shapes[0]")


def _point_rows(db, panel, key, fields):
    """Optional SQL-readable copy of plotted line/scatter samples, never the input DB."""
    arrays = [np.ma.asarray(fields[k]) for k in ("x", "y", "z") if k in fields]
    if len(arrays) < 2 or any(
        a.ndim != 1 or a.dtype.kind not in "iufb" or a.shape != arrays[0].shape for a in arrays
    ):
        return

    def column(a):
        mask = np.ma.getmaskarray(a)
        for i, x in enumerate(np.ma.getdata(a)):
            if mask[i] or not np.isfinite(x):
                yield None
            elif a.dtype.kind in "iub":
                if int(x) > 2**63 - 1:
                    raise ValueError(
                        "Unsigned integer exceeds the SQLite range. Uncheck readable rows to keep the exact arrays."
                    )
                yield int(x)
            else:
                yield float(x)

    def rows():
        for i, coords in enumerate(zip(*(column(a) for a in arrays))):
            yield (panel, key, i, coords[0], coords[1], coords[2] if len(coords) > 2 else None)

    db.executemany("INSERT INTO plot_points VALUES(?,?,?,?,?,?)", rows())


def _capture_figure_lines(fig, lines, db, panel, emit, unique, preserve_ids, crop, view):
    """Store swatch coordinates separately from data traces, even on a cropped tab."""
    if not lines:
        return
    from matplotlib.path import Path as MarkerPath

    emit("from matplotlib.lines import Line2D")
    emit("from matplotlib.transforms import Affine2D")
    for i, line in enumerate(lines):
        transform = getattr(line, "_pfe_transform", line.get_transform())
        if transform is not fig.transFigure and not hasattr(line, "_pfe_figure_map"):
            raise ValueError("Use figure coordinates for figure-level lines.")
        if isinstance(line.get_marker(), MarkerPath):
            raise ValueError("A custom figure marker needs a drawing adapter.")
        key = unique(line.get_gid(), f"figure_line_{i + 1}")
        gid = line.get_gid() if preserve_ids else key
        db.execute("INSERT INTO series_info VALUES(?,?,?,?,?,?,?)",
                   (panel, key, key, "FigureLine", "", "", ""))
        _put(db, panel, key, x=line.get_xdata(orig=False), y=line.get_ydata(orig=False))
        options = dict(
            **_artist_style(line), **_marker_style(line), gid=gid, color=line.get_color(),
            linestyle=_line_pattern(line), linewidth=line.get_linewidth(), marker=line.get_marker(),
            drawstyle=line.get_drawstyle(), solid_capstyle=line.get_solid_capstyle(),
            dash_capstyle=line.get_dash_capstyle(), clip_on=line.get_clip_on(),
        )
        left, bottom, width, height = getattr(line, "_pfe_figure_map", (0, 0, 1, 1))
        if crop is not None:
            left, bottom = left + crop.x0 * width, bottom + crop.y0 * height
            width, height = width * crop.width, height * crop.height
        emit(f"s = data_1[{key!r}]")
        emit(f"symbol = Line2D(s['x'], s['y'], {_kw(**options)})")
        emit(f"symbol._pfe_figure_map = {view((left, bottom, width, height))}")
        emit("left, bottom, width, height = symbol._pfe_figure_map")
        emit("symbol.set_transform(Affine2D().translate(-left, -bottom)"
             ".scale(1 / width, 1 / height) + fig.transFigure)")
        emit("fig.add_artist(symbol)")


def _fixed_lines(fig):
    """Plain line plots expose all positions and ticks without a preliminary draw.

    Limit queries still trigger native autoscaling. The standalone renderer
    still gets its own complete draw and independent coordinate check.
    """
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D

    from .tick_frame import ordinary_ticks

    return (
        type(fig) is Figure and fig.get_layout_engine() is None
        and not (fig.canvas.callbacks.callbacks.get("draw_event") or fig.subfigs
                 or fig.texts or fig.legends or fig.artists or fig.lines)
        and not {"draw", "get_children", "draw_without_rendering"}.intersection(vars(fig))
        and all(
            type(ax) is Axes and ax.get_axes_locator() is None and ax.get_aspect() == "auto"
            and not {"draw", "get_children"}.intersection(vars(ax)) and not ax.callbacks.callbacks
            and not (ax.get_legend() or ax.containers or ax.child_axes or ax.get_agg_filter())
            and ordinary_ticks(ax.xaxis) and ordinary_ticks(ax.yaxis)
            and all(type(o) is Line2D and "draw" not in vars(o)
                    and not o.get_agg_filter() and not o.get_path_effects() for o in ax._children)
            for ax in fig.axes
        )
    )


def _capture(fig, db, preserve_ids=False, points=False, *, panel_view=None, measure_only=False,
             transparent=False, output_dpi=None):
    """Generate explicit native drawing statements. Analysis code never enters the output."""
    import matplotlib as mpl
    from matplotlib.collections import (
        LineCollection,
        PathCollection,
        PolyCollection,
        QuadMesh,
    )
    from matplotlib.axes._secondary_axes import SecondaryAxis
    from matplotlib.container import BarContainer, ErrorbarContainer
    from matplotlib.contour import ContourSet
    from matplotlib.patches import Ellipse, FancyArrowPatch, PathPatch, Polygon, Rectangle, StepPatch
    from matplotlib.quiver import Quiver
    from matplotlib.ticker import FixedFormatter, FixedLocator, FuncFormatter

    from .artist_runtime import _units, _legends, _figure_lines, _legend_handles
    from matplotlib.legend import Legend

    # Layout and transforms are needed, the source raster is not. Avoid
    # stroking hundreds of thousands of segments before the clean replay.
    omit, context_axes = set(),set()
    if panel_view is not None:
        selected, crop = panel_view[:2]
        if len(panel_view) >= 5:
            omit, context_axes = panel_view[3:5]
        axes = list(selected)
    elif measure_only:
        # This can clear an existing Agg canvas. Use only on disposable copies.
        from .markers import figure_markers
        if not _fixed_lines(fig):
            with figure_markers(fig):
                fig.draw_without_rendering()
    else:
        fig.canvas.draw()
    if panel_view is None:
        axes = [ax for ax in fig.axes if not hasattr(ax, "_colorbar")]
    parents = {}
    for axis in axes:
        for child in axis.child_axes:
            if isinstance(child, SecondaryAxis):
                continue
            locator = child.get_axes_locator()
            if (
                child.name != "rectilinear"
                or getattr(locator, "_transform", None) is not axis.transAxes
                or child in parents
                or child in axes
            ):
                raise ValueError("Use an adapter for a transformed or non-rectilinear inset.")
            parents[child] = axis, tuple(locator._bounds)
            axes.append(child)
    symbols = _figure_lines(fig) if panel_view is None else (
        panel_view[5] if len(panel_view) > 5 else []
    )
    if not axes or fig.subfigs or (panel_view is None and (
        fig.images or fig.patches or any(obj not in symbols for obj in (*fig.artists, *fig.lines))
    )):
        raise ValueError("Use an adapter for this figure layout. No partial export was written.")
    _schema(db)
    if points:
        db.execute(
            "CREATE TABLE plot_points(panel TEXT, series TEXT, sample_index INTEGER, x NUMERIC, y NUMERIC, z NUMERIC, PRIMARY KEY(panel,series,sample_index)) WITHOUT ROWID"
        )
    names = set()
    next_index = {}

    def unique(name, fallback):
        name = str(name or fallback)
        base, i = name, next_index.get(name, 2)
        while name in names:
            name, i = f"{base}_{i}", i + 1
        next_index[base] = i
        names.add(name)
        return name

    keys = [unique(ax.get_gid(), f"panel_{i + 1}") for i, ax in enumerate(axes)]
    # Copy only this package's credited gallery metadata. Do not copy
    # user source, read unrelated SQL tables or infer a license by filename.
    from .gallery import data_credit, citation

    origin = getattr(fig, "_pyfigedit_gallery_key", None)
    credit = data_credit(origin) if type(origin) is str else None
    header = _HEADER.rstrip()
    if credit:
        db.execute("CREATE TABLE sources(authors TEXT, url TEXT, license TEXT, changes TEXT)")
        db.execute("INSERT INTO sources VALUES(?,?,?,?)", credit)
        lines = header.splitlines()
        lines[1] = "    " + repr(citation(origin))
        header = "\n".join(lines)
    dense = any(len(ax.lines) >= 128 for ax in axes)
    if dense:
        for name in ("blob", "mask"):
            header = header.replace(f"np.load(BytesIO({name}), allow_pickle=False)",
                                    f"read_column({name})")
        header = header.replace("str(value.dtype) != dtype or list(value.shape) != json.loads(shape)",
                                "not matches(value, dtype, shape)")
        header = header.replace("    def load_panel(", _DENSE_READER + "    def load_panel(")
    code = [header]
    for i, key in enumerate(keys):
        code.append("")

    def emit(line):
        code.append("    " + line if line else "")

    emit("")
    tex = _tex_settings(fig)
    figure_class = ""
    if tex:
        # TeX resolves its preamble at draw time, often well after the
        # function returns. Avoid changing any subsequent user figures.
        emit("from matplotlib.figure import Figure")
        emit(f"tex_settings = {tex!r}")
        emit("class _TeXFigure(Figure):")
        for method in ("draw", "get_tightbbox"):
            emit(f"    def {method}(self, *args, **kwargs):")
            emit("        with plt.rc_context(tex_settings):")
            emit(f"            return super().{method}(*args, **kwargs)")
        emit("with plt.rc_context(tex_settings):")
        figure_class = ", FigureClass=_TeXFigure"
    first_drawing_line = len(code)
    view = ViewLiterals()
    arrow_imported = False
    face = (0.0, 0.0, 0.0, 0.0) if transparent else fig.get_facecolor()
    dpi = source_dpi(fig.dpi if output_dpi is None else output_dpi)
    figsize = view(fig.get_size_inches().tolist(), "size")
    emit(
        f"fig = plt.figure(figsize={figsize}, {_kw(dpi=dpi, facecolor=face, layout='none')}{figure_class})"
    )
    if credit:
        emit(f"fig._pyfigedit_gallery_key = {origin!r}")
    refs, owners, norms = {}, {}, {}
    line_keys = {}
    for i, (ax, panel) in enumerate(zip(axes, keys), 1):
        if (ax.name not in ("rectilinear", "3d", "polar")
                or any(not isinstance(item, Legend) for item in ax.artists) or ax.tables):
            raise ValueError(
                f"{panel} uses a projection, inset, table or custom artist. Use a drawing adapter."
            )
        owners[ax] = f"ax_{i}"
        db.execute(
            "INSERT INTO panels VALUES(?,?,?,?)",
            (panel, ax.get_title() or ax.get_title(loc="left"), ax.get_xlabel(), ax.get_ylabel()),
        )
        emit("")
        emit(f"# Panel {i}")
        shared = ""
        for dim in "xyz" if ax.name == "3d" else "xy":
            siblings = ax._shared_axes[dim].get_siblings(ax)
            first = next((owners[o] for o in axes[: i - 1] if o in siblings), None)
            if first:
                shared += f", share{dim}={first}"
        if ax.name == "3d":
            shared += ", projection='3d'"
        elif ax.name == "polar":
            shared += ", projection='polar'"
        panel_gid = ax.get_gid() if preserve_ids else panel
        if ax in parents:
            owner, bounds = parents[ax]
            emit(
                f"ax_{i} = ax = {owners[owner]}.inset_axes({view(bounds)}, gid={panel_gid!r}, "
                f"facecolor={_color_literal(ax.get_facecolor())}, zorder={_lit(ax.get_zorder())}{shared})"
            )
        else:
            # imshow applies a data aspect ratio within its allocated box.
            # Reusing the already shrunken box applies the aspect twice
            # after a page resize, which separates shared heatmaps.
            image_slot = bool(
                ax.name == "rectilinear"
                and ax.images
                and ax.get_adjustable() == "box"
                and ax.get_axes_locator() is None
            )
            bounds = ax.get_position(original=image_slot or ax.name == "polar").bounds
            emit(
                f"ax_{i} = ax = fig.add_axes({view(bounds)}, gid={panel_gid!r}, facecolor={_color_literal(ax.get_facecolor())}{shared})"
            )
            if image_slot or ax.name == "polar":
                emit(f"ax.set_anchor({_lit(ax.get_anchor())})")
        if ax.name == "polar":
            emit(f"ax.set_theta_direction({_lit(ax.get_theta_direction())})")
            emit(f"ax.set_theta_offset({_lit(ax.get_theta_offset())})")
            emit(f"ax.set_rlabel_position({_lit(ax.get_rlabel_position())})")
            if ax.get_rorigin() != ax.get_rmin():
                emit(f"ax.set_rorigin({_lit(ax.get_rorigin())})")
        if not ax.patch.get_visible():
            emit("ax.patch.set_visible(False)")
        for peer in axes[: i - 1]:
            if ax._twinned_axes.joined(ax, peer):
                emit(f"ax._twinned_axes.join(ax, {owners[peer]})")
                break
        units = _units(ax)
        if any(units):
            emit(f"ax._pyfigedit_units = {units!r}")
        if ax.name == "3d":
            camera = "ortho" if np.isinf(ax._focal_length) else "persp"
            focal = None if camera == "ortho" else float(ax._focal_length)
            emit(f"ax.computed_zorder = {bool(ax.computed_zorder)!r}")
            emit(f"ax.set_proj_type({camera!r},focal_length={focal!r})")
            vertical = "xyz"[getattr(ax, "_vertical_axis", 2)]
            emit(
                f"ax.view_init(elev={float(ax.elev)!r},azim={float(ax.azim)!r},roll={float(ax.roll)!r},vertical_axis={vertical!r})"
            )
            # get_box_aspect already contains Matplotlib's normalization and
            # zoom. A second normalization shifts projected edges at subpixels.
            emit(f"ax._box_aspect = np.asarray({_lit(ax.get_box_aspect())}, dtype=float)")
            emit(f"ax.grid({bool(getattr(ax, '_draw_grid', True))})")
        emit(f"data = data_{i}")

        bars = {p for cont in ax.containers if isinstance(cont, BarContainer) for p in cont.patches}
        # Materializing all four ArtistLists inside this loop was quadratic
        # on spectra and ensembles containing thousands of independent lines.
        lines, images = set(ax.lines), set(ax.images)
        supported = lines | images | set(ax.collections) | set(ax.patches)
        artists = [a for a in ax.get_children() if a in supported and a not in bars]
        artists += [cont for cont in ax.containers if isinstance(cont, BarContainer)]
        if omit:
            artists = [obj for obj in artists if obj not in omit]
        from collections import Counter

        labels = Counter(str(obj.get_label() or "") for obj in artists)
        tags = Counter(_label_tag(t) for t, n in labels.items() if n == 1 and t and not t.startswith("_"))
        collisions = {key for key, count in tags.items() if count > 1}
        compact_lines = (
            len(lines) >= 128
            and len(lines) == len(artists)
            and all(obj in lines for obj in artists)
            and ax.name == "rectilinear"
            and not ax.containers
            and not _legends(ax)
            and not fig.legends
        )
        batch, styles = [], {}

        for j, obj in enumerate(artists, 1):
            name = type(obj).__name__
            label = str(obj.get_label() or "")
            label = label if not label.startswith("_") else ""
            identifier = getattr(obj, "get_gid", lambda: getattr(obj, "_pyfigedit_gid", None))()
            stem = "" if identifier else _series_id(
                obj, name, label if labels[label] == 1 else "", collisions
            )
            key = unique(identifier, f"{panel}.{stem}")
            ref = f"series_{i}_{j}"
            if not compact_lines:
                refs[obj] = ref
            if isinstance(obj, BarContainer):
                options = dict(
                    label=obj.get_label() if not obj.get_label().startswith("_") else None
                )
            else:
                options = _artist_style(obj)
            gid = identifier if preserve_ids else key

            if not compact_lines:
                # Matplotlib can propagate one gid to an error bar's line,
                # caps and stems. Keep these gids for structural selectors
                # and use the unique series key for the database contract.
                db.execute(_INSERT_SERIES, (panel, key, key, name, label, *units))

            def save(panel=panel, key=key, **columns):
                _put(db, panel, key, **columns)
                if points and (obj in lines or isinstance(obj, PathCollection)):
                    _point_rows(db, panel, key, columns)
                emit(f"s = data[{key!r}]")

            if isinstance(obj, ContourSet):
                _contour_artist(obj, ref, gid, options, emit, save, norms, view)
            elif ax.name == "3d":
                _spatial_artist(obj, ref, gid, options, emit, save, view)
            elif obj in lines:
                if obj.get_transform() == ax.transData:
                    transform = ""
                elif obj.get_transform() == ax.get_xaxis_transform():
                    transform = "transform=ax.get_xaxis_transform(), "
                elif obj.get_transform() == ax.get_yaxis_transform():
                    transform = "transform=ax.get_yaxis_transform(), "
                else:
                    raise ValueError(f"{panel}/{key} has a custom line transform.")

                def numbers(values, converted):
                    return values if np.asanyarray(values).dtype.kind in "ifub" else converted

                columns = dict(
                    x=numbers(obj.get_xdata(), obj.get_xdata(orig=False)),
                    y=numbers(obj.get_ydata(), obj.get_ydata(orig=False)),
                )
                marker = obj.get_marker()
                if isinstance(marker, mpl.path.Path):
                    raise ValueError(f"{panel}/{key} needs a custom marker adapter.")
                options.update(
                    color=obj.get_color(),
                    linewidth=obj.get_linewidth(),
                    linestyle=_line_pattern(obj),
                    marker=marker,
                    **_marker_style(obj),
                    drawstyle=obj.get_drawstyle(),
                )
                if obj.get_solid_capstyle() != "projecting":
                    options["solid_capstyle"] = obj.get_solid_capstyle()
                if obj.get_dash_capstyle() != "butt":
                    options["dash_capstyle"] = obj.get_dash_capstyle()
                if compact_lines:
                    options.pop("label")
                    style = _line_style(styles, transform, options)
                    batch.append(_Line(key, name, str(obj.get_label() or ""), gid, columns, style))
                    if points:
                        _point_rows(db, panel, key, columns)
                else:
                    save(**columns)
                    emit(f"{ref}, = ax.plot(s['x'], s['y'], {transform}{_kw(gid=gid, **options)})")
            elif isinstance(obj, BarContainer):
                rects = list(obj.patches)
                for idx, patch in enumerate(rects):
                    refs[patch] = f"{ref}.patches[{idx}]"
                if not rects:
                    raise ValueError("Empty bar container")
                save(
                    x=[p.get_x() for p in rects],
                    y=[p.get_y() for p in rects],
                    w=[p.get_width() for p in rects],
                    h=[p.get_height() for p in rects],
                    face=[p.get_facecolor() for p in rects],
                    edge=[p.get_edgecolor() for p in rects],
                )
                options.update(
                    linewidth=rects[0].get_linewidth(),
                    hatch=rects[0].get_hatch(),
                    zorder=rects[0].get_zorder(),
                    visible=rects[0].get_visible(),
                )
                emit(
                    f"{ref} = ax.bar(s['x'], s['h'], width=s['w'], bottom=s['y'], align='edge', color=s['face'], edgecolor=s['edge'], {_kw(**options)})"
                )
                if gid:
                    emit(f"{ref}._pyfigedit_gid = {gid!r}")
                emit(f"for n, rect in enumerate({ref}.patches):")
                # Axes.bar computes widths by subtraction during unit conversion,
                # even on plain numeric axes. Restore the exact supplied bounds.
                emit("    rect.set_bounds(s['x'][n], s['y'][n], s['w'][n], s['h'][n])")
                for part in ("edge", "face"):
                    absent = [i for i, bar in enumerate(rects) if _patch_color(bar, part) == "none"]
                    if len(absent) == len(rects):
                        emit(f"    rect.set_{part}color('none')")
                    elif absent:
                        emit(f"    if n in {set(absent)!r}: rect.set_{part}color('none')")
                if not preserve_ids:
                    emit(f"    rect.set_gid({key!r} + '_' + str(n))")
            elif isinstance(obj, (Polygon, StepPatch)):
                if obj.get_data_transform() != ax.transData:
                    raise ValueError(f"{key} has custom geometry.")
                options.update(
                    facecolor=_patch_color(obj, "face"),
                    edgecolor=_patch_color(obj, "edge"),
                    fill=obj.get_fill(),
                    linewidth=obj.get_linewidth(),
                    hatch=obj.get_hatch(),
                    linestyle=obj.get_linestyle(),
                )
                if isinstance(obj, StepPatch):
                    values, edges, base = obj.get_data()
                    save(
                        values=values,
                        edges=edges,
                        **({"baseline": base} if base is not None else {}),
                    )
                    emit(
                        f"{ref} = ax.stairs(s['values'],s['edges'],baseline=s.get('baseline'),"
                        f"orientation={obj.orientation!r},{_kw(gid=gid, **options)})"
                    )
                else:
                    save(xy=obj.get_xy())
                    emit("from matplotlib.patches import Polygon")
                    emit(
                        f"{ref} = ax.add_patch(Polygon(s['xy'],closed={obj.get_closed()!r},{_kw(gid=gid, **options)}))"
                    )
            elif isinstance(obj, FancyArrowPatch):
                options.update(_arrow_options(obj, ax, key))
                save(endpoints=obj._posA_posB)
                if not arrow_imported:
                    emit("from matplotlib.patches import FancyArrowPatch")
                    arrow_imported = True
                emit(f"{ref} = ax.add_patch(FancyArrowPatch(*s['endpoints'], {_kw(gid=gid, **options)}))")
            elif isinstance(obj, (Ellipse, PathPatch)):
                if obj.get_data_transform() != ax.transData:
                    raise ValueError(f"Custom patch transform on {key}.")
                options.update(
                    facecolor=_patch_color(obj, "face"),
                    edgecolor=_patch_color(obj, "edge"),
                    fill=obj.get_fill(),
                    linewidth=obj.get_linewidth(),
                    linestyle=obj.get_linestyle(),
                    hatch=obj.get_hatch(),
                )
                if isinstance(obj, Ellipse):
                    save(center=obj.center, width=obj.width, height=obj.height, angle=obj.angle)
                    emit("from matplotlib.patches import Ellipse")
                    emit(
                        f"{ref} = ax.add_patch(Ellipse(s['center'], float(s['width']), float(s['height']),"
                        f"angle=float(s['angle']),{_kw(gid=gid, **options)}))"
                    )
                else:
                    path = obj.get_path()
                    save(
                        vertices=path.vertices,
                        **({"codes": path.codes} if path.codes is not None else {}),
                    )
                    emit("from matplotlib.path import Path as MplPath")
                    emit("from matplotlib.patches import PathPatch")
                    emit(
                        f"{ref} = ax.add_patch(PathPatch(MplPath(s['vertices'],s.get('codes')),{_kw(gid=gid, **options)}))"
                    )
            elif isinstance(obj, Rectangle):
                transform = obj.get_data_transform()
                if obj.angle:
                    raise ValueError(f"{key} uses a transformed rectangle. Use a drawing adapter.")
                if transform == ax.transData:
                    coords = ""
                elif ax.name == "rectilinear" and transform == ax.get_xaxis_transform():
                    coords = "transform=ax.get_xaxis_transform(), "
                elif ax.name == "rectilinear" and transform == ax.get_yaxis_transform():
                    coords = "transform=ax.get_yaxis_transform(), "
                else:
                    raise ValueError(f"{key} uses a transformed rectangle. Use a drawing adapter.")
                save(xy=obj.get_xy(), width=obj.get_width(), height=obj.get_height())
                options.update(facecolor=_patch_color(obj, "face"), edgecolor=_patch_color(obj, "edge"),
                               fill=obj.get_fill(), linewidth=obj.get_linewidth(),
                               linestyle=obj.get_linestyle(), hatch=obj.get_hatch())
                emit(
                    f"{ref} = ax.add_patch(Rectangle(s['xy'], s['width'][()], s['height'][()], "
                    f"{coords}{_kw(gid=gid, **options)}))"
                )
            elif obj in images or isinstance(obj, (PathCollection, QuadMesh, Quiver)):
                arr = obj.get_array()
                mapped = arr is not None and (isinstance(obj, (PathCollection, Quiver)) or arr.ndim == 2)
                palette = {}
                scale = _collection_scale(obj, norms, palette, emit) if mapped else ""
                if obj in images:
                    save(values=arr, **palette)
                    emit(
                        f"{ref} = ax.imshow(s['values'], {_kw(gid=gid, extent=obj.get_extent(), origin=obj.origin, interpolation=obj.get_interpolation(), aspect=ax.get_aspect(), **options)}{scale})"
                    )
                elif isinstance(obj, Quiver):
                    # Rebuild the vector field from its inputs. The polygons in
                    # get_paths() are transient, screen-dependent arrowheads.
                    if obj.get_offset_transform() != ax.transData or np.any(obj.Umask):
                        raise ValueError(f"{key} needs an adapter for transformed or masked vectors.")
                    xy = obj.get_offsets()
                    vectors = dict(x=xy[:, 0], y=xy[:, 1], u=obj.U, v=obj.V, **palette)
                    values = ""
                    if mapped:
                        vectors["values"] = arr
                        values = ", s['values']"
                    else:
                        vectors["colors"] = obj.get_facecolors()
                        values = ", color=s['colors']"
                    if isinstance(obj.angles, str):
                        options["angles"] = obj.angles
                    else:
                        vectors["angles"] = obj.angles
                        values += ", angles=s['angles']"
                    for name in ("scale", "scale_units", "units", "width", "pivot", "minlength",
                                 "minshaft", "headwidth", "headlength", "headaxislength"):
                        options[name] = getattr(obj, name)
                    save(**vectors, edges=obj.get_edgecolors(), widths=obj.get_linewidths())
                    emit(
                        f"{ref} = ax.quiver(s['x'], s['y'], s['u'], s['v']{values}, "
                        f"edgecolors=s['edges'], linewidths=s['widths'], {_kw(gid=gid, **options)}{scale})"
                    )
                elif isinstance(obj, QuadMesh):
                    coords = obj.get_coordinates()
                    save(values=arr, x=coords[..., 0], y=coords[..., 1], **palette)
                    emit(
                        f"{ref} = ax.pcolormesh(s['x'], s['y'], s['values'], shading='auto', {_kw(gid=gid, **options)}{scale})"
                    )
                else:
                    if len(obj.get_paths()) != 1 or obj.get_offset_transform() != ax.transData:
                        raise ValueError(
                            f"{key} requires an adapter for multiple paths or custom offsets."
                        )
                    path = obj.get_paths()[0]
                    offsets = obj.get_offsets()
                    values = dict(
                        x=offsets[:, 0],
                        y=offsets[:, 1],
                        sizes=obj.get_sizes(),
                        marker=path.vertices,
                        widths=obj.get_linewidths(),
                        edges=obj.get_edgecolors(),
                    )
                    if path.codes is not None:
                        values["codes"] = path.codes
                    values["colors"] = arr if mapped else obj.get_facecolors()
                    save(**values, **palette)
                    emit("from matplotlib.path import Path as MarkerPath")
                    emit("marker = MarkerPath(s['marker'], s.get('codes'))")
                    edge = getattr(obj, "_original_edgecolor", None)
                    edge_arg = "'face'" if isinstance(edge, str) and edge == "face" else "s['edges']"
                    emit(
                        f"{ref} = ax.scatter(s['x'], s['y'], s=s['sizes'], marker=marker, c=s['colors'], edgecolors={edge_arg}, linewidths=s['widths'], {_kw(gid=gid, **options)}{scale})"
                    )
                _attached_colorbar(obj, ref, emit, view)

            elif isinstance(obj, (PolyCollection, LineCollection)):
                if obj.get_transform() != ax.transData:
                    raise ValueError(
                        f"{key} uses transformed geometry. Port this collection explicitly."
                    )
                poly = isinstance(obj, PolyCollection)
                extra, args = {}, ""
                edge = getattr(obj, "_original_edgecolor", None)
                edge_arg = "s['edge']"
                if isinstance(edge, str) and edge == "face":
                    edge_arg = "'face'"
                elif edge is None and obj.get_array() is not None:
                    # Explicit RGBA would turn off scalar mapping on line strokes.
                    edge_arg = "None"
                if obj.get_array() is not None:
                    # Keep scalar samples live. Saving the post-draw RGBA values
                    # alone would break the link to the scale and its colorbar.
                    extra["values"] = obj.get_array()
                    args = ", array=s['values']" + _collection_scale(obj, norms, extra, emit)
                if getattr(obj, "_offsets", None) is not None:
                    transform = obj.get_offset_transform()
                    if (isinstance(transform, mpl.transforms.AffineDeltaTransform)
                            and transform._base_transform == ax.transData):
                        emit("from matplotlib.transforms import AffineDeltaTransform")
                        offset_transform = "AffineDeltaTransform(ax.transData)"
                    elif transform == ax.transData:
                        offset_transform = "ax.transData"
                    elif isinstance(transform, mpl.transforms.IdentityTransform):
                        offset_transform = "None"
                    else:
                        raise ValueError(f"{key} uses a custom collection offset transform.")
                    extra["offsets"] = obj.get_offsets()
                    args += f", offsets=s['offsets'], offset_transform={offset_transform}"
                if obj._capstyle is not None:
                    options["capstyle"] = obj.get_capstyle()
                if obj._joinstyle is not None:
                    options["joinstyle"] = obj.get_joinstyle()
                if not poly and getattr(obj, "_us_linestyles", None):
                    # Use unscaled dash lengths. Matplotlib applies linewidth
                    # scaling when it constructs the new collection.
                    options["linestyles"] = obj._us_linestyles
                # get_segments() discards NaNs and turns masked error bars
                # into shape (0,). Keep native (n, 2) paths and their gaps.
                from .segments import segment_array

                block = segment_array(obj)
                parts = [] if block is not None else [path.vertices for path in obj.get_paths()]
                band = _band(obj) if poly and not extra else None
                if band is not None:
                    save(**band)
                    face = obj.get_facecolors()
                    edge = obj.get_edgecolors()
                    options.update(
                        facecolor=face[0] if len(face) else "none",
                        edgecolor=edge[0] if len(edge) else "none",
                        linewidth=obj.get_linewidths()[0] if len(obj.get_linewidths()) else 0,
                    )
                    emit(
                        f"{ref} = ax.fill_between(s['x'], s['y1'], s['y2'], {_kw(gid=gid, **options)})"
                    )
                    continue
                if block is not None or (not poly and parts and len({v.shape for v in parts}) == 1):
                    save(
                        segments=block if block is not None else np.asarray(parts),
                        edge=obj.get_edgecolors(),
                        width=obj.get_linewidths(),
                        **extra,
                    )
                    dense = block is not None or (len(parts) >= 1024 and parts[0].shape == (2, 2))
                    limits = ", autolim=False" if dense else ""
                    emit(
                        f"{ref} = ax.add_collection(LineCollection(s['segments'], colors={edge_arg}, linewidths=s['width'], {_kw(gid=gid, **options)}{args}){limits})"
                    )
                    if dense:
                        emit("ax.update_datalim(s['segments'].reshape(-1, 2))")
                    _attached_colorbar(obj, ref, emit, view)
                    continue
                vals = {f"part_{k}": v for k, v in enumerate(parts)}
                save(
                    **vals,
                    face=obj.get_facecolors(),
                    edge=obj.get_edgecolors(),
                    width=obj.get_linewidths(),
                    **extra,
                )
                kind = "PolyCollection" if poly else "LineCollection"
                emit("parts = [s['part_' + str(k)] for k in range(" + str(len(parts)) + ")]")
                if poly:
                    kind = "PolyCollection"
                    emit(
                        "parts = [p[:-1] if len(p) and np.array_equal(p[0], p[-1]) else p for p in parts]"
                    )
                face_arg = "'none'" if not len(obj.get_facecolors()) else "s['face']"
                emit(
                    f"{ref} = ax.add_collection({kind}(parts, facecolors={face_arg},edgecolors={edge_arg},linewidths=s['width'],{_kw(gid=gid, **options)}{args}))"
                )
                _attached_colorbar(obj, ref, emit, view)
            else:
                raise ValueError(
                    f"Unsupported {name} in {panel}. Port it as an explicit result series."
                )

        if batch:
            line_keys[i] = _store_lines(db, panel, units, batch, i, emit)
        # Keep the lines, caps and stems as one editable measurement series.
        # A container created only inside legend() is invisible to subsequent
        # edits and the legend will keep the old style on a portable replay.
        errors = [c for c in ax.containers if isinstance(c, ErrorbarContainer)]
        if errors:
            emit("from matplotlib.container import ErrorbarContainer")
        for number, error in enumerate(errors, 1):
            line, caps, stems = error.lines
            if (line is not None and line not in refs) or not all(
                artist in refs for artist in (*caps, *stems)
            ):
                continue
            name = f"errors_{i}_{number}"
            cap_refs = ", ".join(refs[artist] for artist in caps)
            stem_refs = ", ".join(refs[artist] for artist in stems)
            fields = _kw(
                has_xerr=bool(error.has_xerr),
                has_yerr=bool(error.has_yerr),
                label=error.get_label(),
            )
            emit(
                f"{name} = ErrorbarContainer(({refs.get(line, 'None')}, "
                f"tuple([{cap_refs}]), tuple([{stem_refs}])), {fields})"
            )
            emit(f"ax.add_container({name})")
            refs[error] = name
        emit(f"ax.set_axisbelow({ax.get_axisbelow()!r})")
        if ax.name == "3d":
            if ax.get_zscale() != "linear":
                if ax.get_zscale() not in ("log", "symlog"):
                    raise ValueError("Use an explicit adapter for this Z scale.")
                emit(f"ax.set_zscale({ax.get_zscale()!r}{_scale_options(ax.zaxis)})")
            emit(f"ax.set_zlim({view(ax.get_zlim(), 'zlim')}, view_margin=0)")
            for dim, axis in (("x", ax.xaxis), ("y", ax.yaxis), ("z", ax.zaxis)):
                grid = axis._axinfo["grid"]
                style = _kw(
                    color=grid["color"], linewidth=grid["linewidth"], linestyle=grid["linestyle"]
                )
                emit(f"ax.{dim}axis._axinfo['grid'].update({style})")
                if not axis.gridlines.get_visible():
                    emit(f"ax.{dim}axis.gridlines.set_visible(False)")
                ticks = axis.get_major_ticks()
                if ticks:
                    tick = ticks[0]
                    style = _kw(
                        labelsize=tick.label1.get_fontsize(),
                        labelcolor=tick.label1.get_color(),
                        labelrotation=tick.label1.get_rotation(),
                        pad=tick.get_pad(),
                        color=tick.tick1line.get_color(),
                        width=tick.tick1line.get_markeredgewidth(),
                        length=tick.tick1line.get_markersize(),
                        direction=tick.get_tickdir(),
                    )
                    emit(f"ax.tick_params(axis={dim!r}, {style})")
            emit(
                f"ax.set_zlabel({ax.get_zlabel()!r}, labelpad={_lit(ax.zaxis.labelpad, layout=True)}, {_kw(**_font(ax.zaxis.label))})"
            )
        for dim, axis in [("x", ax.xaxis), ("y", ax.yaxis)]:
            scale = axis.get_scale()
            if scale != "linear":
                emit(f"ax.set_{dim}scale({scale!r}{_scale_options(axis)})")
            margin = ", view_margin=0" if ax.name == "3d" else ""
            limits = view(getattr(ax, "get_" + dim + "lim")(), dim + "lim")
            emit(f"ax.set_{dim}lim({limits}{margin})")
            emit(
                f"ax.set_{dim}label({axis.label.get_text()!r}, labelpad={_lit(axis.labelpad, layout=True)}, {_kw(**_font(axis.label))})"
            )
            if ax.name == "3d":
                continue
            if not axis.get_visible():
                emit(f"ax.{dim}axis.set_visible(False)")
            emit(f"ax.{dim}axis.set_label_position({axis.get_label_position()!r})")
            if axis.get_ticks_position() not in ("default", "unknown"):
                emit(f"ax.{dim}axis.set_ticks_position({axis.get_ticks_position()!r})")
            if scale in ("linear", "log") and ax.name == "rectilinear":
                _minor_ticks(axis, dim, emit)
                major = axis.get_major_locator()
                if isinstance(major, mpl.ticker.MultipleLocator):
                    emit("from matplotlib import ticker as mticker")
                    emit(
                        f"ax.{dim}axis.set_major_locator(mticker.MultipleLocator({_lit(major._edge.step)}, offset={_lit(major._offset)}))"
                    )
            ticks = axis.get_major_ticks()
            if ticks:
                tick = ticks[0]
                first, second = ("bottom", "top") if dim == "x" else ("left", "right")
                opts = _kw(
                    labelsize=tick.label1.get_fontsize(),
                    labelcolor=tick.label1.get_color(),
                    labelfontfamily=tick.label1.get_fontfamily(),
                    color=tick.tick1line.get_color(),
                    width=tick.tick1line.get_markeredgewidth(),
                    length=tick.tick1line.get_markersize(),
                    direction=tick.get_tickdir(),
                    labelrotation=tick.label1.get_rotation(),
                    pad=tick.get_pad(),
                    # Older scripts can leave string-valued flags such as 'on'.
                    # Serialize them as values, never as Python identifiers.
                    **{
                        first: tick.tick1line.get_visible(),
                        second: tick.tick2line.get_visible(),
                        "label" + first: tick.label1.get_visible(),
                        "label" + second: tick.label2.get_visible(),
                    },
                )
                emit(f"ax.tick_params(axis={dim!r}, {opts})")
                grid = tick.gridline
                if grid.get_visible():
                    emit(
                        f"ax.grid(True, axis={dim!r}, {_kw(color=grid.get_color(), linestyle=grid.get_linestyle(), linewidth=grid.get_linewidth(), alpha=grid.get_alpha())})"
                    )
            if isinstance(axis.get_major_formatter(), mpl.ticker.NullFormatter):
                emit(f"ax.{dim}axis.set_major_formatter(plt.NullFormatter())")
            locator = axis.get_major_locator()
            number_format = _number_format(axis.get_major_formatter())
            # Polar axes may wrap even a deliberately empty FixedLocator.
            if ax.name == "polar" and dim == "y":
                locator = getattr(locator, "base", locator)
            formatter = _ticker_format(axis.get_major_formatter())
            if formatter:
                emit("from matplotlib import ticker as mticker")
                if isinstance(locator, FixedLocator) or axis.get_converter() is not None:
                    positions = axis.get_majorticklocs()
                    emit(f"ax.{dim}axis.set_major_locator(mticker.FixedLocator({_lit(positions)}))")
                emit(f"ax.{dim}axis.set_major_formatter({formatter})")
            elif number_format and not isinstance(locator, FixedLocator) and axis.get_converter() is None:
                emit(
                    f"ax.{dim}axis.set_major_formatter(plt.FuncFormatter("
                    f"lambda x, pos: {number_format!r}.format(x)))"
                )
            elif (
                isinstance(locator, FixedLocator)
                or axis.get_converter() is not None
                or isinstance(axis.get_major_formatter(), (FixedFormatter, FuncFormatter))
            ):
                locs = axis.get_majorticklocs()
                labels = axis.get_major_formatter().format_ticks(locs)
                emit(f"ax.{dim}axis.set_ticks({_lit(locs)}, labels={labels!r})")
                emit(f"ax.set_{dim}lim({limits})")
        if ax.name == "3d":
            # Rebuild locators after setting scales. Use locators directly
            # so an outlying tick does not expand explicit XYZ limits.
            emit("from matplotlib import ticker as mticker")
            for dim, axis in zip("xyz", (ax.xaxis, ax.yaxis, ax.zaxis)):
                loc = axis.get_major_locator()
                fmt = axis.get_major_formatter()
                formatter = _ticker_format(fmt)
                ticker = f"ax.{dim}axis"
                if isinstance(loc, FixedLocator) or isinstance(
                    fmt, (FixedFormatter, FuncFormatter)
                ):
                    positions = axis.get_majorticklocs()
                    emit(f"{ticker}.set_major_locator(mticker.FixedLocator({_lit(positions)}))")
                    if not formatter and type(fmt).__name__ != "ScalarFormatter":
                        labels = fmt.format_ticks(positions)
                        emit(f"{ticker}.set_major_formatter(mticker.FixedFormatter({labels!r}))")
                elif isinstance(loc, mpl.ticker.MultipleLocator):
                    emit(
                        f"{ticker}.set_major_locator(mticker.MultipleLocator({_lit(loc._edge.step)}, offset={_lit(loc._offset)}))"
                    )
                elif isinstance(loc, mpl.ticker.NullLocator):
                    emit(f"{ticker}.set_major_locator(mticker.NullLocator())")
                elif type(loc) is mpl.ticker.MaxNLocator:
                    options = _kw(
                        nbins=loc._nbins,
                        steps=loc._steps,
                        integer=loc._integer,
                        symmetric=loc._symmetric,
                        prune=loc._prune,
                        min_n_ticks=loc._min_n_ticks,
                    )
                    emit(f"{ticker}.set_major_locator(mticker.MaxNLocator({options}))")
                if formatter:
                    emit(f"{ticker}.set_major_formatter({formatter})")
                if not axis.get_visible():
                    emit(f"{ticker}.set_visible(False)")
        for child in ax.child_axes:
            if isinstance(child, SecondaryAxis):
                _secondary_axis(child, emit)
        for loc, title in [
            ("center", ax.title),
            ("left", ax._left_title),
            ("right", ax._right_title),
        ]:
            if title.get_text():
                pad = float(ax.titleOffsetTrans.transform((0, 0))[1]) * 72 / fig.dpi
                emit(
                    f"ax.set_title({title.get_text()!r}, loc={loc!r}, pad={_lit(pad, layout=True)}, {_kw(**_font(title))})"
                )
        for edge, spine in ax.spines.items():
            emit(
                f"ax.spines[{edge!r}].set({_kw(visible=spine.get_visible(), color=spine.get_edgecolor(), linewidth=spine.get_linewidth())})"
            )
        for j, text in enumerate(ax.texts):
            if text in omit:
                continue
            name = text.get_gid() if preserve_ids else unique(text.get_gid(), f"{panel}_text_{j + 1}")
            if ax.name == "3d" and hasattr(text, "get_position_3d"):
                style = _font(text)
                # Text3D computes its rotation from the projected direction.
                style.pop("rotation")
                emit(
                    f"ax.text(*{_lit(text.get_position_3d())}, {text.get_text()!r}, "
                    f"{_kw(gid=name, **style)})"
                )
                continue
            if text.get_transform() == ax.transAxes:
                transform = "ax.transAxes"
            elif text.get_transform() == ax.transData or hasattr(text, "xycoords"):
                transform = "ax.transData"
            else:
                raise ValueError("Custom text transform. Supply an explicit drawing adapter.")
            emit(_text(text, "ax", name, transform, view))
        # Axes3D disables the ordinary 2D frame even with visible XYZ axes.
        if ax in context_axes:
            emit("ax.set_axis_off()")
            emit("ax.patch.set_visible(False)")
            emit("for loc in ('left','center','right'): ax.set_title('',loc=loc)")
            emit("ax.set_xlabel('')")
            emit("ax.set_ylabel('')")
        elif not getattr(ax, "_axis3don", ax.axison):
            emit("ax.set_axis_off()")
        if not ax.get_visible():
            emit("ax.set_visible(False)")

    # A standalone ScalarMappable can describe an entire row of panels.
    # It is not a child of any Axes and has no source artist in refs.
    standalone = fig.axes if panel_view is None else panel_view[2] if len(panel_view)>2 else []
    for i, cax in enumerate(a for a in standalone if hasattr(a, "_colorbar")):
        cb = cax._colorbar
        mapped = cb.mappable
        if mapped in refs:
            continue
        columns = {}
        palette = _palette(mapped, columns)
        if columns:
            name = unique(None, f"scale_{i + 1}")
            db.execute(
                "INSERT INTO series_info VALUES(?,?,?,?,?,?,?)",
                (keys[0], name, name, "ScalarMappable", "", "", ""),
            )
            _put(db, keys[0], name, **columns)
            emit(f"s = data_1[{name!r}]")
        norm = norms.get(id(mapped.norm))
        if not norm:
            norm = norms[id(mapped.norm)] = f"norm_{len(norms) + 1}"
            emit(f"{norm} = {_norm(mapped)}")
        emit("from matplotlib.cm import ScalarMappable")
        emit(f"scale = ScalarMappable(norm={norm}, cmap={palette})")
        bounds = cax.get_position(original=True).bounds
        opts = _kw(
            orientation=cb.orientation,
            extend=cb.extend,
            spacing=cb.spacing,
            drawedges=cb.drawedges,
            extendfrac=cb.extendfrac,
            extendrect=cb.extendrect,
            boundaries=cb.boundaries,
            values=cb.values,
        )
        emit(
            f"bar = fig.colorbar(scale, cax=fig.add_axes({view(bounds)}, gid={cax.get_gid()!r}), {opts})"
        )
        axis = cax.yaxis if cb.orientation == "vertical" else cax.xaxis
        emit(f"bar.set_label({axis.label.get_text()!r}, {_kw(**_font(axis.label))})")
        _bar_type(cb, axis, emit)

    if panel_view is not None:
        # Remap the selected axes and attached scales together, preserving
        # physical plot size and native camera projection in a smaller figure.
        emit("fig._pfe_split_view = True")
        emit(f"left, bottom, width, height = {view(crop.bounds, 'crop')}")
        # set_position also moves every twinned peer. Read all positions
        # first so each peer gets the same single crop transform.
        emit("bounds = [panel.get_position(original=True).bounds for panel in fig.axes]")
        emit("for panel, (x, y, w, h) in zip(fig.axes, bounds, strict=True):")
        emit("    panel.set_position([(x-left)/width, (y-bottom)/height, w/width, h/height])")
        emit("fig.set_size_inches(fig.get_size_inches() * [width, height], forward=False)")
    _capture_figure_lines(fig, symbols, db, keys[0], emit, unique, preserve_ids,
                          crop if panel_view is not None else None, view)
    for j, text in enumerate(fig.texts if panel_view is None else ()):
        emit(
            _text(
                text,
                "fig",
                text.get_gid() if preserve_ids else unique(text.get_gid(), f"figure_text_{j + 1}"),
                "fig.transFigure",
                view,
            )
        )
    figure_legends = _legends(fig) if panel_view is None else (
        panel_view[6] if len(panel_view) > 6 else []
    )
    for owner in [*axes, fig]:
        legends = figure_legends if owner is fig else _legends(owner)
        if owner is not fig and owner.get_legend() is not None:
            legends = legends[1:] + legends[:1]
        for lg in legends:
            if lg in omit:
                continue
            handles = [
                h
                for group in (axes if owner is fig else [owner])
                for h in _legend_handles(group)[0]
            ]
            labels = [t.get_text() for t in lg.get_texts()]
            if len(legends) > 1 and handles:
                by_label = {h.get_label(): h for h in handles}
                if len(by_label) == len(handles) and all(label in by_label for label in labels):
                    handles = [by_label[label] for label in labels]
            implicit_composite = False
            if not handles and owner is not fig:
                # legend(["A", "B"]) uses implicit artist order even with no labels.
                implicit = _legend_handles(owner, implicit=True)
                handles = implicit[:len(labels)]
                if len(implicit) > len(labels):
                    from matplotlib.offsetbox import DrawingArea

                    # A tuple legend can draw multiple plotted artists per entry.
                    # Truncating to the label count would associate the wrong lines.
                    implicit_composite = any(
                        len(box.get_children()) > 1
                        for box in lg._legend_handle_box.findobj(DrawingArea)
                    )
            if handles and len(handles) == len(labels):
                # An explicitly reordered legend must not switch series on export.
                names = [h.get_label() for h in handles]
                if len(set(names)) == len(names) and set(names) == set(labels):
                    by_label = dict(zip(names, handles, strict=True))
                    handles = [by_label[label] for label in labels]
            glyphs = None
            # Explicit proxies can have different colors, widths and order
            # from the plotted lines, even with the same number of labels.
            from matplotlib.lines import Line2D
            from .artist_runtime import _legend_matches

            custom_lines = any(
                isinstance(handle, Line2D)
                and isinstance(proxy, Line2D)
                and (
                    not _legend_matches(proxy, handle, lg)
                    or not np.isclose(proxy.get_linewidth(), handle.get_linewidth())
                )
                for handle, proxy in zip(handles, lg.legend_handles)
            )
            if (
                (owner is fig and panel_view is not None)
                or len(handles) != len(labels)
                or not all(h in refs for h in handles)
                or getattr(lg, "_custom_handler_map", None)
                or implicit_composite
                or custom_lines
            ):
                glyphs = _legend_artwork(lg)
                emit("from matplotlib.lines import Line2D")
                handle_code = "[Line2D([], []) for _ in range(" + str(len(labels)) + ")]"
            else:
                handle_code = "[" + ", ".join(refs[h] for h in handles) + "]"
            # Keep native anchoring across changes of DPI, including right-aligned
            # legends. Convert custom anchors into figure coordinates only once.
            box = lg.get_bbox_to_anchor().transformed(fig.transFigure.inverted())
            if panel_view is not None:
                from matplotlib.transforms import BboxTransformFrom
                box = box.transformed(BboxTransformFrom(crop))
            props = _kw(
                _view=view,
                loc=lg._loc,
                bbox_to_anchor=tuple(box.bounds) if lg._bbox_to_anchor is not None
                or (owner is fig and panel_view is not None) else None,
                borderaxespad=lg.borderaxespad,
                frameon=lg.get_frame_on(),
                framealpha=lg.get_frame().get_alpha(),
                borderpad=lg.borderpad,
                labelspacing=lg.labelspacing,
                handlelength=lg.handlelength,
                handleheight=lg.handleheight,
                handletextpad=lg.handletextpad,
                columnspacing=lg.columnspacing,
                ncols=lg._ncols,
                title=lg.get_title().get_text(),
                fontsize=lg.get_texts()[0].get_fontsize() if labels else None,
            )
            name = owners.get(owner, "fig")
            emit(
                f"legend = {name}.legend({handle_code}, {labels!r}, bbox_transform=fig.transFigure, {props})"
            )
            if lg.get_gid():
                emit(f"legend.set_gid({lg.get_gid()!r})")
            if not lg.get_visible():
                emit("legend.set_visible(False)")
            if owner is not fig and lg is not owner.get_legend():
                emit(f"{name}.add_artist(legend)")
                emit(f"{name}.legend_ = None")
            if glyphs is not None:
                _restore_legend_artwork(emit, glyphs)
            if lg.get_title().get_text():
                emit(f"legend.get_title().set({_kw(**_font(lg.get_title()))})")
            for index, t in enumerate(lg.get_texts()):
                emit(f"legend.get_texts()[{index}].set({_kw(**_font(t))})")
    if tex:
        code[first_drawing_line:] = [
            "    " + line if line else line for line in code[first_drawing_line:]
        ]
    emit("return fig")
    import pprint

    if line_keys:
        import inspect
        from textwrap import indent
        from .line_batch import _line_copier, draw_lines

        helper = "\n".join(inspect.getsource(fn) for fn in (_line_copier, draw_lines))
        helper = indent(helper, "    ") + "\n"
        code[0] = code[0].replace("    def load_panel(", helper + "    def load_panel(")

    for i, panel in enumerate(keys, 1):
        metadata = db.execute(
            "SELECT series,gid,kind,x_unit,y_unit FROM series_info WHERE panel=? ORDER BY series",
            (panel,),
        )
        mapping = {key: (gid, kind, x_unit, y_unit) for key, gid, kind, x_unit, y_unit in metadata}
        prefix = ""
        names = line_keys.get(i)
        if names:
            # Draw order belongs to this renderer, never to the replacement DB.
            prefix = f"        keys_{i} = {_json_list(names)}\n"
            contract = mapping[names[0]][1:]
        if (names and len(names) == len(mapping)
                and all(fields == (key, *contract) for key, fields in mapping.items())):
            spec = f"{{key: (key, *{contract!r}) for key in keys_{i}}}"
        elif len(mapping) >= 128:
            spec = (
                "{name: tuple(fields) for name, fields in json.loads("
                + repr(json.dumps(mapping, ensure_ascii=False, separators=(",", ":")))
                + ").items()}"
            )
        else:
            spec = pprint.pformat(mapping, width=78, sort_dicts=True).replace(
                "\n", "\n            "
            )
        code[i] = prefix + f"        data_{i} = load_panel(db, {panel!r},\n            {spec})"
    code[0] = view.save(db, keys[0], code[0])
    source = "\n".join(code) + "\n"
    compile(source, "figure.py", "exec")
    return source


def capture(fig, edits=None, *, preserve_ids=False, points=False, panel_view=None, measure_only=False,
            transient=False, transparent=False, output_dpi=None):
    """Build a two-member archive from an already computed Figure."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "results.sqlite"
        with closing(sqlite3.connect(path)) as db:
            source = _capture(
                fig,
                db,
                preserve_ids=preserve_ids or bool(edits),
                points=points,
                panel_view=panel_view,
                measure_only=measure_only,
                transparent=transparent,
                output_dpi=output_dpi,
            )
            if points and not db.execute("SELECT 1 FROM plot_points LIMIT 1").fetchone():
                raise ValueError(
                    "No numeric lines or scatter points found. Uncheck readable rows to export arrays."
                )
            db.commit()
        if edits:
            from .artists import describe
            from .codes import versions

            original = {"source": source, "arguments": {}}
            nodes = [{"id": "fig", "kind": "figure"}] if edits.keys() == {"fig"} else describe(fig)
            variants = versions(original, "make_figure", edits, nodes)
            source = variants["function"] or variants["paste"]
            if not source:
                raise ValueError("Could not combine these edits into one callable.")
        origin = getattr(fig, "_pyfigedit_gallery_key", None)
        if isinstance(origin, str) and origin.startswith("paper:"):
            # Keep the attribution, change history and MIT terms legible in
            # the file and in make_figure.__doc__, including after copying.
            from .gallery import citation

            credit = citation(origin)
            body = ast.parse(source).body[0]
            if ast.get_docstring(body, clean=False) != credit:
                raise ValueError("Missing paper attribution in generated code.")
            first = body.body[0]
            lines = source.splitlines(keepends=True)
            block = (
                "    (\n"
                + "".join(
                    "        " + repr(line) + "\n" for line in credit.splitlines(keepends=True)
                )
                + "    )\n"
            )
            source = "".join(lines[: first.lineno - 1]) + block + "".join(lines[first.end_lineno :])
        if path.stat().st_size > MAX_BYTES or len(source.encode()) > MAX_TEXT:
            raise ValueError("Result exceeds the project size limit.")
        buf = BytesIO()
        # Internal pairs are unpacked immediately. Only compress user downloads.
        with ZipFile(buf, "w", ZIP_STORED if transient else ZIP_DEFLATED, compresslevel=1) as archive:
            archive.writestr("figure.py", source)
            archive.write(path, "results.sqlite")
        return buf.getvalue()


def transfer_contract(scene, warnings=()):
    return {
        "digest": scene["integrity"]["digest"],
        "checked": scene["integrity"].get("checked"),
        "views": scene.get("nativeViews", []),
        "notice": scene.get("projectionNotice", ""),
        "warnings": warnings,
    }


def check_transfer(expected, actual):
    if not expected:
        return
    digest = expected["digest"] if isinstance(expected, dict) else expected
    if isinstance(expected, dict):
        cameras = expected["views"]
        replay = actual["views"]
        if len(cameras) != len(replay) or any(
            any(a[key] != b[key] for key in ("angles", "projection", "focal", "vertical"))
            or (a["panel"] and a["panel"] != b["panel"])
            for a, b in zip(cameras, replay)
        ):
            raise ValueError("The replay changed a native 3D panel or its camera. Export canceled.")
    if digest != actual["digest"]:
        raise ValueError(
            "Replayed data differs from the source. A manual drawing adapter is required."
        )


def write_pair(raw, out, expected=None, *, verifier=None, ready=None, report=None):
    """Commit the two outputs together after a clean replay. Never replace user files."""
    from .studio import Studio

    target = Path(out).expanduser().absolute()
    if os.path.lexists(target):
        raise FileExistsError(f"Choose a new output directory. {target} already exists.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(BytesIO(raw)) as archive:
        source = archive.read("figure.py").decode("utf8")
        contents = archive.read("results.sqlite")
    nodes = ast.parse(source).body
    if (
        len(nodes) != 1
        or not isinstance(nodes[0], ast.FunctionDef)
        or nodes[0].name != "make_figure"
    ):
        raise ValueError("Renderer must contain one make_figure function.")
    with closing(Studio(
        {"source": source, "filename": "figure.py", "entry": "make_figure", "name": "figure"},
        {"results.sqlite": contents},
    )) as check:
        if ready is None:
            actual, _ = check._transfer(replay=True, verifier=verifier)
        else:
            # --open keeps this independent verification interpreter alive.
            # It receives only the generated pair, never the author's globals.
            frame = check.run(_renderer=verifier)
            actual = transfer_contract(frame["scene"], frame.get("warnings", ()))
        check_transfer(expected, actual)
        if report is not None:
            original = expected if isinstance(expected, dict) else {}
            report["series_checked"] = actual["checked"]
            report["native_3d_axes"] = len(actual["views"])
            issues = [original.get("notice"), *original.get("warnings", ()), *actual["warnings"]]
            report["warnings"] = [
                msg for msg in dict.fromkeys(issues)
                if msg and not re.fullmatch(
                    r"Suppressed \d+ (show|close|pause)\(\) call\(s\) while capturing the figure\.", msg
                )
            ]
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            stage = Path(tmp) / "result"
            stage.mkdir()
            (stage / "results.sqlite").write_bytes(contents)
            (stage / "figure.py").write_text(source, encoding="utf8")
            if os.path.lexists(target):
                raise FileExistsError(target)
            stage.rename(target)
        if ready is not None:
            ready(check, target)
    return target / "figure.py", target / "results.sqlite"


def _capture_live_figure(source):
    """Isolate the caller's live Figure without a server or a second Python startup."""
    import pickle

    from matplotlib.backends.backend_agg import FigureCanvasAgg

    from .integrity import coordinates, native_views, verify_coordinates
    from .native3d import projection_notice
    from .snapshot import figure_snapshot, limit_callbacks

    with limit_callbacks(source) as calibrated:
        snapshot = figure_snapshot(source, calibrated, lazy_segments=True, detached=True)
    fig = pickle.loads(snapshot)
    del snapshot
    FigureCanvasAgg(fig)
    baseline = coordinates(fig)
    expected = {"views": native_views(fig), "notice": projection_notice(fig)}
    raw = capture(fig, measure_only=True, transient=True)
    expected["digest"] = verify_coordinates(fig, baseline)["digest"]
    return expected, raw


def freeze(source, /, *args, out, require_3d=False, cells=None, figure_index=None,
           _ready=None, _report=None, **options):
    """Freeze trusted code. Cells and populated figures are numbered from one."""
    from .process import Worker

    is_file = isinstance(source, (str, os.PathLike)) and "\n" not in str(source)
    notebook = is_file and str(source).lower().endswith(".ipynb")
    if notebook and not cells:
        raise ValueError("Choose reviewed notebook cells with cells=[...] or --cells. Count from 1 including Markdown.")
    if cells is not None:
        if not notebook:
            raise ValueError("Use cells only with a Python .ipynb file.")
        options["cells"] = cells
    if figure_index is not None:
        if type(figure_index) is not int or figure_index < 1:
            raise ValueError("figure_index must be a positive integer, starting at 1.")
        if not (callable(source) or notebook or
                (is_file and str(source).lower().endswith((".py", ".pyw"))) or
                (isinstance(source, str) and "\n" in source)):
            raise ValueError("Choose a figure by index only when running plotting code.")
    target = Path(out).expanduser().absolute()
    if os.path.lexists(target):
        raise FileExistsError(f"Choose a new output directory. {target} already exists.")
    # Import Matplotlib in the isolated verifier while the source is drawn.
    # It receives only the finished pair and never runs the author's analysis.
    with tempfile.TemporaryDirectory() as root, closing(Worker(root, rendering=True)) as verifier:
        return _freeze(source, args, target, require_3d, options, verifier, _ready, _report, figure_index)


def _freeze(source, args, out, require_3d, options, verifier, ready=None, report=None, figure_index=None):
    import sys

    from .app import Editor, edit

    if hasattr(source, "to_plotly_json") or (isinstance(source, dict) and "data" in source):
        from .native3d import from_plotly_3d

        source = from_plotly_3d(source)
        require_3d = require_3d or True
    if (
        # A live Figure already has its class loaded. Avoid importing a
        # third Matplotlib instance in the parent for path/text inputs.
        type(source) is getattr(sys.modules.get("matplotlib.figure"), "Figure", None)
        and not args
        and not options
        and not hasattr(source, "_pyfigedit_panels")
    ):
        expected, raw = _capture_live_figure(source)
    elif isinstance(source, Editor):
        if not source.studio.active:
            raise ValueError("Run the source in this editor first.")
        expected = transfer_contract(source.studio.active.result["scene"])
        raw = source.studio.capture(source.studio.active.token)
    elif (options.keys() <= {"entry", "cwd", "timeout", "files", "arguments", "data", "cells"}
          and (callable(source) or isinstance(source, (str, os.PathLike))
               and ("\n" in str(source) or str(source).lower().endswith((".py", ".pyw", ".ipynb"))))):
        # A one-shot conversion needs no listener or window for the source.
        from .app import _prepare_studio

        studio, _ = _prepare_studio(source, *args, **options)
        with closing(studio):
            expected, raw = studio._transfer(figure_index=figure_index)
    else:
        if figure_index is not None or "cells" in options:
            raise ValueError("Use a plotting function, script or notebook without an existing layout.")
        with edit(source, *args, **options, block=False, open_browser=False) as session:
            expected, raw = session.studio._transfer()
    if require_3d:
        wanted = (
            set()
            if require_3d is True
            else ({require_3d} if isinstance(require_3d, str) else set(require_3d))
        )
        missing = wanted - {v["panel"] for v in expected["views"]}
        if not expected["views"] or missing:
            raise ValueError(
                "Expected native 3D axes. Supply original XYZ arrays and a 3D renderer before "
                "projection. A 2D drawing cannot recover depth."
                + (" Missing: " + ", ".join(sorted(missing)) if missing else "")
            )
    if expected.get("notice") and report is None:
        import warnings

        warnings.warn(expected["notice"], UserWarning, stacklevel=2)
    return write_pair(raw, out, expected, verifier=verifier, ready=ready, report=report)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run trusted plotting code once and freeze the plotted results."
    )
    parser.add_argument("source", type=Path)
    parser.add_argument("--entry", default="")
    parser.add_argument("--cells", type=int, nargs="+", help="Reviewed code cells in order, from 1 including Markdown.")
    parser.add_argument("--figure-index", type=int, help="Populated figure in creation order, starting at 1.")
    parser.add_argument("--data", action="append", type=Path, default=[])
    parser.add_argument("--arguments", type=json.loads, default={})
    parser.add_argument("--cwd", type=Path)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--require-3d", action="store_true", help="Reject flat input without native 3D axes.")
    parser.add_argument("--out", type=Path, required=True, help="New output folder")
    parser.add_argument(
        "--open", action="store_true", help="Open the converted renderer in the web editor"
    )
    parser.add_argument("--no-browser", action="store_true", help="Print the private local address")
    args = parser.parse_args(argv)
    if args.source.suffix.lower() not in {".py", ".pyw", ".ipynb"}:
        parser.error(
            "Choose a reviewed Python file or notebook with --cells. Review saved projects in the editor."
        )
    def open_checked(studio, target):
        from .app import _serve

        print(f"Saved {target / 'figure.py'} and {target / 'results.sqlite'}. "
              "Review annotations, scales and styling.")
        _serve(studio, 0, False, not args.no_browser, True, True)

    try:
        script, database = freeze(
            args.source,
            _ready=open_checked if args.open else None,
            out=args.out,
            entry=args.entry,
            cells=args.cells,
            figure_index=args.figure_index,
            arguments=args.arguments,
            files=args.data,
            cwd=args.cwd,
            timeout=args.timeout,
            require_3d=args.require_3d,
        )
    except (OSError, ValueError, RuntimeError, TypeError) as exc:
        parser.error(str(exc))
    if not args.open:
        print(f"Saved {script} and {database}. Review annotations, scales and styling.")


if __name__ == "__main__":
    main()
