"""Run old PyFigEdit numeric line loops with the current bulk renderer.

This is only used after a trusted Run in a private worker. Source, file
contents, entry points and exported code stay untouched. A modified loader,
custom loop body, nonliteral style, or unrelated script keeps its own path.
"""

import ast
import hashlib
import json

# Exact 0.4.5 dense loader from the first "import json" through the
# read-only SQLite pragma. Docstrings and credit lines vary by figure.
_DENSE_045 = "fdf0f132c6a275346565518f68c1092e98616226efa94dc475b5eaa75b509801"


def _pairs(expr):
    if (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Attribute)
        and isinstance(expr.func.value, ast.Name)
        and expr.func.value.id == "json"
        and expr.func.attr == "loads"
        and len(expr.args) == 1
        and not expr.keywords
        and isinstance(expr.args[0], ast.Constant)
        and type(expr.args[0].value) is str
    ):
        pairs = json.loads(expr.args[0].value)
    elif isinstance(expr, ast.List):
        pairs = ast.literal_eval(expr)
    else:
        return None
    if not isinstance(pairs, list) or not all(
        isinstance(pair, (list, tuple))
        and len(pair) == 2
        and isinstance(pair[0], str)
        and (pair[1] is None or isinstance(pair[1], str))
        for pair in pairs
    ):
        return None
    return pairs


def _line_loop(loop, lines):
    if (
        loop.orelse
        or len(loop.body) != 2
        or loop.end_lineno != loop.lineno + 2
        or lines[loop.lineno] != "        s = data[series_key]"
        or not lines[loop.lineno - 1].startswith("    for series_key, artist_id in ")
    ):
        return None
    text = lines[loop.end_lineno - 1]
    plot = text.startswith("        ax.plot(s['x'], s['y'], gid=artist_id, ")
    if not plot and not text.startswith(
        "        ax.add_line(Line2D(s['x'], s['y'], gid=artist_id, "
    ):
        return None
    last = loop.body[-1]
    if not isinstance(last, ast.Expr) or not isinstance(last.value, ast.Call):
        return None
    call = last.value
    if not plot:
        if (
            len(call.args) != 1
            or call.keywords
            or not isinstance(call.args[0], ast.Call)
        ):
            return None
        call = call.args[0]
    if len(call.args) != 2 or not call.keywords or call.keywords[0].arg != "gid":
        return None
    attrs = call.keywords[1:]
    # Each original call provides its own explicit color. An implicit color
    # would instead advance the axes property cycle once per row.
    keys = {kw.arg for kw in attrs}
    if not {"color", "linestyle", "marker", "linewidth", "drawstyle"} <= keys:
        return None
    if not keys <= {
        "label",
        "zorder",
        "alpha",
        "visible",
        "rasterized",
        "color",
        "linewidth",
        "linestyle",
        "marker",
        "markersize",
        "markeredgewidth",
        "markeredgecolor",
        "markerfacecolor",
        "fillstyle",
        "markevery",
        "drawstyle",
    } or len(keys) != len(attrs):
        return None
    for kw in attrs:
        v = ast.literal_eval(kw.value)
        if not isinstance(v, (str, bool, int, float, tuple)):
            return None
    pairs = _pairs(loop.iter)
    if pairs is None:
        return None
    if len(pairs) < 128:
        return ""
    raw = json.dumps(pairs, ensure_ascii=True, separators=(",", ":"))
    style = ", ".join(ast.unparse(kw) for kw in attrs)
    return f"    _pfe_bulk_draw(ax, data, json.loads({raw!r}), plot={plot!r}, {style})"


def optimized_source(source):
    """Adapt only the standalone, fixed-format line loops from 0.4.4 and 0.4.5."""
    if (
        len(source) < 12000
        or "    for series_key, artist_id in " not in source
        or "_pfe_bulk_draw" in source
    ):
        return source
    code = source.replace("\r\n", "\n")
    if not code.startswith('def make_figure(database="results.sqlite"):\n'):
        return source
    from .transport import _DENSE_READER, _HEADER

    header = _HEADER[_HEADER.index("    import json\n") :].rstrip()
    newer = header.replace(
        "value = np.load(BytesIO(blob), allow_pickle=False)",
        "value = read_column(blob)",
    )
    newer = newer.replace(
        "mask = np.load(BytesIO(mask), allow_pickle=False)", "mask = read_column(mask)"
    )
    newer = newer.replace(
        "str(value.dtype) != dtype or list(value.shape) != json.loads(shape)",
        "not matches(value, dtype, shape)",
    )
    newer = newer.replace("    def load_panel(", _DENSE_READER + "    def load_panel(")
    try:
        tree = ast.parse(code)
        if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
            return source
        fn = tree.body[0]
        if not ast.get_docstring(fn) or len(fn.body) < 3:
            return source
        lines = code.split("\n")
        start = fn.body[1].lineno - 1
        rest = "\n".join(lines[start:])
        boundary = header.splitlines()[-1]
        end = rest.find(boundary + "\n")
        if end < 0:
            return source
        old = rest[: end + len(boundary)]
        if (
            old != header
            and hashlib.sha256(old.encode("utf-8")).hexdigest() != _DENSE_045
        ):
            return source
        # A function that consumes loop-local names or reflects on locals
        # is not a generated replay. Never remove those bindings from it.
        changes = []
        for stmt in fn.body[1:]:
            if isinstance(stmt, ast.For):
                replacement = _line_loop(stmt, lines)
                if replacement is None:
                    return source
                if replacement:
                    changes.append((stmt.lineno - 1, stmt.end_lineno, replacement))
                continue
            if any(
                isinstance(node, ast.Name)
                and node.id
                in ("series_key", "artist_id", "s", "locals", "vars", "exec", "eval")
                for node in ast.walk(stmt)
            ):
                return source
        if not changes:
            return source
        for first, end, call in reversed(changes):
            lines[first:end] = [call, "", ""]
        scope = "\n".join(lines[:start]) + "\n"
        scope += "    from pyfigedit.line_batch import draw_lines as _pfe_bulk_draw\n"
        return scope + newer + "\n".join(lines[start:])[len(old) :]
    except (ValueError, SyntaxError, TypeError, RecursionError):
        return source
