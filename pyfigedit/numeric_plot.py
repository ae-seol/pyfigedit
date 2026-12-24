"""Use an attached, native line as a style template in simple numeric plot loops.

Only the private worker's execution AST is instrumented. Keep Python in charge of
every iteration, expression and argument. In particular, this never runs a loop
twice, inspects user data ahead of time, or rewrites a source or output file.
"""

import ast
import types
import warnings

import matplotlib as mpl
import numpy as np
from matplotlib import units
from matplotlib.axes import Axes
from matplotlib.axes._base import _process_plot_var_args
from matplotlib.axis import Axis
from matplotlib.figure import Figure, _stale_figure_callback
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.pyplot import _auto_draw_if_interactive
from matplotlib.transforms import Bbox, TransformedBbox

from .line_batch import _line_copier
from .snapshot import defer_collection

_CLONE = _line_copier()

# Bind these before evaluating the source. Do not bypass a plotting hook
# installed by the author.
_RANGE = range
_UPDATE_UNITS = Axis.update_units
_SHOWWARNING = warnings.showwarning
_PLOT = Axes.plot
_ADD = Axes.add_line
_SET_PROPS = Axes._set_artist_props
_UPDATE_LIMITS = Axes._update_line_limits
_UPDATE_DATALIM = Axes.update_datalim
_AUTOSCALE = Axes._request_autoscale_view
_INIT = Line2D.__init__
_SET_DATA = Line2D.set_data
# An explicit or cycled color overrides lines.color. Dashed lines, path
# effects and sketch parameters carry mutable state and stay native.
_RC = tuple(
    k
    for k in mpl.rcParams
    if k.startswith(("lines.", "markers."))
    and k != "lines.color"
    and not k.endswith("_pattern")
)
_STYLE = frozenset(
    """
    color c linewidth lw linestyle ls marker markersize ms markeredgewidth mew
    markeredgecolor mec markerfacecolor mfc alpha zorder visible rasterized
    antialiased aa clip_on
""".split()
)


def _candidate(call):
    if not (
        isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "plot"
        and isinstance(call.func.value, ast.Name)
        and len(call.args) == 2
        and not any(isinstance(arg, ast.Starred) for arg in call.args)
    ):
        return False
    return all(kw.arg in ("label", "gid") or kw.arg in _STYLE for kw in call.keywords)


def _loop_calls(statements):
    # Recurse into conditionals, never through a nested definition, class,
    # with/try boundary or another loop. Each for is visited independently.
    for stmt in statements:
        if isinstance(stmt, ast.If):
            yield from _loop_calls(stmt.body)
            yield from _loop_calls(stmt.orelse)
        elif isinstance(stmt, ast.Expr) and _candidate(stmt.value):
            yield stmt.value


_UFUNCS = {name: obj for name, obj in vars(np).items() if type(obj) is np.ufunc}


def _plain_statements(body):
    # Resolve literal conditionals for analysis only. Neither branch of the
    # execution tree is removed or replaced.
    for stmt in body:
        if isinstance(stmt, ast.If):
            test = stmt.test
            if (
                isinstance(test, ast.Compare)
                and len(test.ops) == 1
                and isinstance(test.ops[0], (ast.Eq, ast.NotEq))
                and isinstance(test.left, ast.Constant)
                and isinstance(test.comparators[0], ast.Constant)
            ):
                equal = test.left.value == test.comparators[0].value
                take = equal == isinstance(test.ops[0], ast.Eq)
                yield from _plain_statements(stmt.body if take else stmt.orelse)
                continue
        yield stmt


def _pure_plan(loop):
    """Recognize a counted loop of numeric assignments and one final plot.

    No access to the axes or any artists is permitted between calls. Unknown
    operators, mutable inputs, other Python calls and nested loops take the
    ordinary path with immediate limit updates.
    """
    it = loop.iter
    if (
        loop.orelse
        or not isinstance(loop.target, ast.Name)
        or not isinstance(it, ast.Call)
        or not isinstance(it.func, ast.Name)
        or it.func.id != "range"
        or it.keywords
        or not all(isinstance(a, (ast.Constant, ast.Name)) for a in it.args)
    ):
        return None
    statements = list(_plain_statements(loop.body))
    if not statements or not isinstance(statements[-1], ast.Expr):
        return None
    call = statements[-1].value
    if not _candidate(call) or any(
        not isinstance(kw.value, ast.Constant) for kw in call.keywords
    ):
        return None
    writes = {loop.target.id}
    reads, funcs, expressions = set(), set(), []
    for stmt in statements[:-1]:
        if (
            not isinstance(stmt, ast.Assign)
            or len(stmt.targets) != 1
            or not isinstance(stmt.targets[0], ast.Name)
        ):
            return None
        target = stmt.targets[0].id
        if target in writes or any(
            isinstance(n, ast.Name) and n.id == target
            for expr in expressions + [stmt.value]
            for n in ast.walk(expr)
        ):
            return None
        writes.add(target)
        expressions.append(stmt.value)
    if writes & {call.func.value.id, "range", "np"}:
        return None
    for expr in [*expressions, *it.args, *call.args]:
        for node in ast.walk(expr):
            if isinstance(node, ast.Name):
                reads.add(node.id)
            elif isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Attribute) or node.keywords:
                    return None
            elif isinstance(node, ast.Attribute):
                if (
                    not isinstance(node.value, ast.Name)
                    or node.value.id != "np"
                    or node.attr not in _UFUNCS
                ):
                    return None
                funcs.add(node.attr)
            elif isinstance(node, ast.Constant):
                if type(node.value) not in (int, float, bool):
                    return None
            elif not isinstance(
                node,
                (
                    ast.Load,
                    ast.BinOp,
                    ast.UnaryOp,
                    ast.operator,
                    ast.unaryop,
                    ast.Subscript,
                    ast.Slice,
                    ast.Tuple,
                ),
            ):
                return None
    if "np" in reads and not funcs:
        return None
    names = ["range"] + (["np"] if funcs else []) + sorted(reads - writes - {"np"})
    return call, names, funcs


def prepare_plot_loops(tree, env, source):
    """Route only discarded two-vector plot calls through a guarded fast path."""
    prefix = "_pfe_numeric_plot_"
    if (
        mpl.__version_info__[:2] not in ((3, 10), (3, 11))
        or prefix in source
        or any(type(k) is str and k.startswith(prefix) for k in env)
    ):
        return
    nodes = list(ast.walk(tree))
    reflective = {
        "globals",
        "locals",
        "dir",
        "vars",
        "eval",
        "exec",
        "setattr",
        "Line2D",
        "Axes",
    }
    if any(isinstance(n, ast.Name) and n.id in reflective for n in nodes):
        return
    if any(
        isinstance(n, ast.Attribute)
        and not isinstance(n.ctx, ast.Load)
        and (n.attr in {"plot", "add_line", "_make_line"} or n.attr.startswith("set_"))
        for n in nodes
    ):
        return
    grouped = {}
    for loop in nodes:
        if not isinstance(loop, ast.For):
            continue
        plan = _pure_plan(loop)
        for call in _loop_calls(loop.body):
            name = prefix + str(len(env))
            if plan and plan[0] is call:
                grouped[loop] = name
                env[name] = _GroupedPlot(plan[2])
                call.args.extend(
                    ast.copy_location(ast.Name(id=k, ctx=ast.Load()), call.func)
                    for k in plan[1]
                )
            else:
                env[name] = _NumericPlot()
            call.args.insert(0, call.func)
            call.func = ast.copy_location(ast.Name(id=name, ctx=ast.Load()), call.func)
    if grouped:

        class Scope(ast.NodeTransformer):
            def visit_For(self, node):
                self.generic_visit(node)
                if node not in grouped:
                    return node
                helper = ast.Name(id=grouped[node], ctx=ast.Load())
                scope = ast.With(items=[ast.withitem(context_expr=helper)], body=[node])
                return ast.fix_missing_locations(ast.copy_location(scope, node))

        Scope().visit(tree)


def _ordinary(ax, x, y):
    if (
        type(ax) is not Axes
        or type(x) is not np.ndarray
        or type(y) is not np.ndarray
        or x.ndim != 1
        or y.shape != x.shape
        or not 0 < len(x) <= 1000
        or x.dtype.kind not in "biuf"
        or y.dtype.kind not in "biuf"
        or ax.xaxis.have_units()
        or ax.yaxis.have_units()
        or getattr(ax.xaxis.update_units, "__func__", None) is not _UPDATE_UNITS
        or getattr(ax.yaxis.update_units, "__func__", None) is not _UPDATE_UNITS
        or type(ax.figure) is not Figure
        or ax.stale_callback is not _stale_figure_callback
        or (
            ax.figure.stale_callback is not None
            and ax.figure.stale_callback is not _auto_draw_if_interactive
        )
        or mpl.is_interactive()
        or ax.callbacks.callbacks
        or ax.figure.canvas.callbacks.callbacks.get("draw_event")
        or type(ax._get_lines) is not _process_plot_var_args
        or getattr(ax.add_line, "__func__", None) is not _ADD
        or getattr(ax._set_artist_props, "__func__", None) is not _SET_PROPS
        or getattr(ax._update_line_limits, "__func__", None) is not _UPDATE_LIMITS
        or getattr(ax.update_datalim, "__func__", None) is not _UPDATE_DATALIM
        or type(ax.dataLim) is not Bbox
        or getattr(ax._request_autoscale_view, "__func__", None) is not _AUTOSCALE
        or Line2D.__init__ is not _INIT
        or Line2D.set_data is not _SET_DATA
        or "_make_line" in vars(ax._get_lines)
        or "_plot_args" in vars(ax._get_lines)
        or type(ax.patch) is not Rectangle
        or ax.patch.get_data_transform() is not ax.transAxes
        or ax.patch.get_xy() != (0, 0)
        or ax.patch.get_width() != 1
        or ax.patch.get_height() != 1
        or ax.patch.angle != 0
    ):
        return False
    # A registered numeric converter may fire even before have_units() is true.
    registry = units.registry
    if any(
        t in registry
        for t in (np.ndarray, *x.dtype.type.__mro__, *y.dtype.type.__mro__)
    ):
        return False
    processor = ax._get_lines
    cycle = getattr(processor, "_prop_cycle", processor)
    items = getattr(cycle, "_cycler_items", None)
    return bool(items) and items[0].keys() == {"color"} and not (
        {"get_next_color", "_getdefaults", "getdefaults"} & vars(cycle).keys()
    )


class _NumericPlot:
    def __init__(self):
        self.hits = 0
        self.state = self.style = None
        self.templates = {}

    def __call__(self, method, x, y, /, **kw):
        self.hits += 1
        if (
            self.hits < 16
            or type(method) is not types.MethodType
            or method.__func__ is not _PLOT
            or type(kw.get("label")) not in (str, type(None))
            or type(kw.get("gid")) not in (str, type(None))
            or any(
                type(v) not in (str, bool, int, float)
                for k, v in kw.items() if k not in ("label", "gid")
            )
            or not _ordinary(method.__self__, x, y)
        ):
            return method(x, y, **kw)

        ax = method.__self__
        rc = mpl.rcParams
        if (
            rc["path.effects"]
            or rc["path.sketch"] is not None
            or type(rc["lines.markeredgecolor"]) is not str
            or type(rc["lines.markerfacecolor"]) is not str
        ):
            return method(x, y, **kw)
        state = (
            ax,
            ax.patch,
            id(ax.transAxes),
            id(ax.transData),
            id(ax._children),
            tuple(map(rc._get, _RC)),
        )
        if self.state != state:
            self.templates.clear()
            self.state = state
        # Each call site has fixed keyword names. Bound storage for loops
        # that vary an explicit palette or line width on every iteration.
        key = tuple((type(v), v) for k, v in kw.items() if k not in ("label", "gid"))
        self.style, self.clip = self.templates.get(key, (None, None))
        if self.style is None:
            lines = method(x, y, **kw)
            (line,) = lines
            # Copy the dictionary now. A later set_color(), remove() or draw()
            # on the original line must never change the template.
            if (
                type(line) is Line2D
                and line.get_transform() is ax.transData
                and not line.get_path_effects()
                and not line.get_sketch_params()
                and type(line.get_clip_box()) is TransformedBbox
                and not line.is_dashed()
                and type(line.get_marker()) is str
                # Math glyphs depend on font settings at construction time.
                and "$" not in line.get_marker()
            ):
                self.style = vars(line).copy()
                self.clip = TransformedBbox(Bbox.unit(), line.clipbox._transform)
                if len(self.templates) < 16:
                    self.templates[key] = self.style, self.clip
            return lines

        line = self._clone(ax, x, y, kw)
        # Other statements may observe intermediate limits or call autoscale.
        ax._update_line_limits(line)
        ax._children.append(line)
        ax.stale = True
        ax._request_autoscale_view()
        return [line]

    def _clone(self, ax, x, y, kw):
        label = kw.get("label") or f"_child{len(ax._children)}"
        line = _CLONE(self.style, x, y, kw.get("gid"), label)
        if "color" not in kw and "c" not in kw:
            # _ordinary admits color-only cycles. Consume exactly one entry,
            # including when the author resets the palette inside the loop.
            cycle = getattr(ax._get_lines, "_prop_cycle", ax._get_lines)
            line.set_color(cycle.get_next_color())
        # A source can still access the clip through ax.lines. Keep independent
        # bounds attached to the same axes transform.
        line.clipbox = TransformedBbox(Bbox.unit(), self.clip._transform)
        line.clipbox._points = self.clip.get_points().copy()
        line.clipbox._invalid = 0
        return line


class _GroupedPlot(_NumericPlot):
    """Batch only the data-limit reduction, with one real artist per call."""

    def __init__(self, funcs):
        self.funcs = funcs

    def __enter__(self):
        super().__init__()
        self.pending = []
        self.active = None
        self.allowed = True

    def _flush(self):
        if self.pending:
            self.state[0].update_datalim(np.concatenate(self.pending))
            self.pending.clear()

    def __exit__(self, *exc):
        try:
            self._flush()
        finally:
            if self.active is not None:
                self.active.__exit__(*exc)
                self.active = None
            self.allowed = False

    def _plain(self, values):
        if (
            values[0] is not _RANGE
            or np.geterrcall() is not None
            or warnings.showwarning is not _SHOWWARNING
        ):
            return False
        if self.funcs:
            if values[1] is not np or any(
                vars(np).get(f) is not _UFUNCS[f] for f in self.funcs
            ):
                return False
            values = values[1:]
        return all(
            type(v) in (int, float, bool)
            or type(v) is np.ndarray
            and v.dtype.kind in "biuf"
            for v in values[1:]
        )

    def __call__(self, method, x, y, /, *values, **kw):
        if self.active is not None:
            if (
                type(method) is types.MethodType
                and method.__func__ is _PLOT
                and method.__self__ is self.state[0]
                and type(x) is type(y) is np.ndarray
                and x.shape == y.shape == self.shape
                and x.dtype == self.xdtype
                and y.dtype == self.ydtype
            ):
                ax = self.state[0]
                line = self._clone(ax, x, y, kw)
                ax._children.append(line)
                self.pending.append(line._xy)
                if len(self.pending) == 512:
                    self._flush()
                return [line]
            self.__exit__(None, None, None)
        result = super().__call__(method, x, y, **kw)
        if self.allowed and self.style is not None:
            self.allowed = self._plain(values)
            if self.allowed:
                self.shape, self.xdtype, self.ydtype = x.shape, x.dtype, y.dtype
                self.active = defer_collection(True)
                self.active.__enter__()
        return result
