"""Execute trusted plotting source once and export standalone edited builders.

Execution is deliberately not a security sandbox.  The application runs this
module in an isolated, noninteractive worker; arbitrary user code keeps its real
traceback.  Output functions are temporarily suppressed so capture never writes
over an authored image or opens a window.
"""

from __future__ import annotations

import ast
import builtins
import inspect
import symtable
import sys
import textwrap
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any


@dataclass
class BuildResult:
    fig: Any
    entry: str
    warnings: list[str]
    figures: int


_PLOT_CALLS = {
    "figure",
    "subplots",
    "subplot",
    "subplot_mosaic",
    "plot",
    "scatter",
    "imshow",
    "matshow",
    "pcolormesh",
    "contour",
    "contourf",
    "hist",
    "bar",
    "barh",
    "boxplot",
    "violinplot",
    "pie",
    "errorbar",
    "stem",
    "step",
    "heatmap",
    "lineplot",
    "regplot",
    "displot",
    "jointplot",
    "Figure",
}
_PREFERRED = {
    "make_figure": 30,
    "create_figure": 28,
    "build_figure": 28,
    "plot_figure": 26,
    "make_plot": 26,
    "create_plot": 24,
    "plot": 22,
    "main": 20,
    "build": 12,
}


def list_entries(source: str) -> list[str]:
    """List public top-level functions, in source order (syntax errors propagate)."""
    return [
        node.name
        for node in ast.parse(source).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and not node.name.startswith("_")
    ]


def _choose_entry(tree: ast.Module) -> str:
    functions = {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and not node.name.startswith("_")
    }
    scores: dict[str, int] = {}
    calls: dict[str, set[str]] = {}
    for name, node in functions.items():
        score = _PREFERRED.get(name, 0)
        if any(part in name.lower() for part in ("plot", "figure", "chart")):
            score += 12
        calls[name] = set()
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                called = child.func
                if isinstance(called, ast.Attribute) and called.attr in _PLOT_CALLS:
                    score += 8
                elif isinstance(called, ast.Name):
                    calls[name].add(called.id)
                    if called.id in _PLOT_CALLS:
                        score += 8
        if name.startswith(("load", "read", "fetch", "get_data")):
            score -= 30
        scores[name] = score
    # A conventional entry calling a plotting helper should win over the helper.
    base = dict(scores)
    for name in scores:
        scores[name] += max((max(base.get(other, 0), 0) for other in calls[name]), default=0)
    positive = [name for name in functions if scores[name] > 0]
    if positive:
        return max(positive, key=lambda name: scores[name])
    if len(functions) == 1:
        name = next(iter(functions))
        if not name.startswith(("load", "read", "fetch", "get_data")):
            return name
    return ""


def _figure_from(value: Any):
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

    if isinstance(value, Figure):
        return value
    if isinstance(value, Axes):
        return value.figure
    if isinstance(value, (tuple, list)):
        for part in value:
            figure = _figure_from(part)
            if figure is not None:
                return figure
    if isinstance(value, dict):
        for part in value.values():
            figure = _figure_from(part)
            if figure is not None:
                return figure
    return None


def _has_content(figure):
    return bool(figure.texts or any(axis.has_data() or axis.texts for axis in figure.axes))


class _Capture:
    def __init__(self):
        self.created: list[Any] = []
        self.outputs: dict[str, int] = {}
        self.originals: list[tuple[Any, str, Any]] = []

    def __enter__(self):
        import matplotlib.pyplot as plt
        from matplotlib.figure import Figure

        original_init = Figure.__init__

        def figure_init(figure, *args, **kwargs):
            original_init(figure, *args, **kwargs)
            self.created.append(figure)

        def suppress(name):
            def no_output(*args, **kwargs):
                self.outputs[name] = self.outputs.get(name, 0) + 1
                return None

            return no_output

        patches = [
            (Figure, "__init__", figure_init),
            (Figure, "savefig", suppress("savefig")),
            (Figure, "show", suppress("show")),
            (plt, "savefig", suppress("savefig")),
            (plt, "show", suppress("show")),
            (plt, "close", suppress("close")),
            (plt, "pause", suppress("pause")),
        ]
        for owner, name, replacement in patches:
            self.originals.append((owner, name, getattr(owner, name)))
            setattr(owner, name, replacement)
        return self

    def __exit__(self, *exc):
        for owner, name, original in reversed(self.originals):
            setattr(owner, name, original)

    def select(self, result=None, figure_index=None):
        figure = _figure_from(result)
        if figure is not None:
            if not any(item is figure for item in self.created):
                self.created.append(figure)
        if figure_index is not None:
            populated = [item for item in self.created if _has_content(item)]
            if type(figure_index) is not int or not 1 <= figure_index <= len(populated):
                raise ValueError(
                    f"Figure {figure_index} is unavailable. Found {len(populated)} populated "
                    "figures in creation order, numbered from 1."
                )
            return populated[figure_index - 1]
        if figure is not None:
            return figure
        if self.created:
            return next(
                (item for item in reversed(self.created) if _has_content(item)), self.created[-1]
            )
        raise ValueError(
            "The source did not create or return a Matplotlib Figure. "
            "Select a plotting function or add a plotting statement."
        )


@contextmanager
def _import_context(filename: str, module_dir=""):
    path = Path(filename).expanduser().resolve()
    directory = Path(module_dir).resolve() if module_dir else path.parent
    package_parts: list[str] = []
    package_root = directory
    while (package_root / "__init__.py").is_file():
        package_parts.insert(0, package_root.name)
        package_root = package_root.parent
    original = list(sys.path)
    paths = [str(directory), str(Path.cwd()), str(package_root)]
    sys.path[:0] = list(dict.fromkeys(paths))
    try:
        yield path, ".".join(package_parts)
    finally:
        sys.path[:] = original


def _resolve(value: Any, namespace: dict[str, Any]):
    from .inputs import is_reference

    if is_reference(value):
        name = value[1:]
        if name not in namespace:
            raise ValueError(f"Argument reference {value!r} was not found in runtime data.")
        return namespace[name]
    return value


def _call(function, arguments: dict[str, Any], external: dict[str, Any], env):
    signature = inspect.signature(function)
    namespace = {**external, **env}
    values = {name: _resolve(value, namespace) for name, value in arguments.items()}
    for name, parameter in signature.parameters.items():
        if name in values or parameter.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        ):
            continue
        if name in external:
            values[name] = external[name]
        elif parameter.default is inspect.Parameter.empty and name in env:
            values[name] = env[name]
    positional = []
    keywords = dict(values)
    for name, parameter in signature.parameters.items():
        if parameter.kind is inspect.Parameter.POSITIONAL_ONLY:
            if name in keywords:
                positional.append(keywords.pop(name))
            elif parameter.default is not inspect.Parameter.empty:
                positional.append(parameter.default)
            else:
                raise TypeError(
                    f"Missing required plotting argument: {name!r}. "
                    "Supply it in arguments or runtime data."
                )
    try:
        signature.bind(*positional, **keywords)
    except TypeError as error:
        raise TypeError(
            f"Cannot call plotting function {function.__name__}: {error}. "
            "Supply matching runtime data or explicit arguments."
        ) from error
    result = function(*positional, **keywords)
    if inspect.isawaitable(result):
        if inspect.iscoroutine(result):
            result.close()
        raise TypeError("Async plotting functions are not supported; use a normal def.")
    return result


def build(
    source: str,
    entry: str = "",
    arguments: dict | None = None,
    filename: str = "figure.py",
    namespace: dict | None = None,
    *,
    module_dir="",
    numeric_plots=False,
    figure_index=None,
) -> BuildResult:
    """Build one Figure from trusted source, preserving normal Python diagnostics.

    ``$name`` argument values refer to runtime variables. Matching function
    parameters are filled from ``namespace`` automatically. Namespace objects
    are passed directly, so arrays and DataFrames are never converted to JSON.
    """
    import matplotlib.pyplot as plt
    import numpy as np

    tree = ast.parse(source, filename=filename)
    selected = entry or _choose_entry(tree)
    external = dict(namespace or {})
    supplied = dict(arguments or {})
    if selected and not entry:
        definition = next(
            (
                node
                for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == selected
            ),
            None,
        )
        positional = definition.args.posonlyargs + definition.args.args
        required = {
            arg.arg for arg in positional[: len(positional) - len(definition.args.defaults)]
        }
        required.update(
            arg.arg
            for arg, default in zip(definition.args.kwonlyargs, definition.args.kw_defaults)
            if default is None
        )
        parameter_names = {arg.arg for arg in positional + definition.args.kwonlyargs}
        guards = [node for node in tree.body if _is_main_guard(node)]
        if (
            required - external.keys() - supplied.keys()
            or not parameter_names.intersection(external.keys() | supplied.keys())
        ) and any(
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Name)
            and child.func.id == selected
            for guard in guards
            for child in ast.walk(guard)
        ):
            # The guard supplies arguments through its own loaders/setup. Treat
            # that whole program as a script instead of guessing its data flow.
            selected = ""
    env: dict[str, Any] = {"plt": plt, "np": np}
    # Avoid importing the optional table library for every new plot.
    if "pd" in source and any(isinstance(n, ast.Name) and n.id=="pd" for n in ast.walk(tree)):
        try:
            import pandas as pd
        except ImportError:
            pass
        else:
            env["pd"] = pd
    from .inputs import source_globals

    env.update(source_globals(source, external))
    # Arguments are also globals for scripts containing helper definitions. The
    # selected entry is resolved again after intrinsic source setup completes.
    references = {**external, **env}
    env.update({key: _resolve(value, references) for key, value in supplied.items()})
    warnings: list[str] = []
    with _import_context(filename, module_dir) as (path, package):
        env.update(
            __name__="__pyfigedit__" if selected else "__main__",
            __file__=str(path),
            __package__=package or None,
        )
        if numeric_plots and ".plot" in source and "for" in source:
            from .numeric_plot import prepare_plot_loops

            prepare_plot_loops(tree, env, source)
        with _Capture() as capture:
            called_during_setup = False
            prior_profile = sys.getprofile()
            can_profile = prior_profile is None or callable(prior_profile)

            def record_entry(frame, event, arg):
                nonlocal called_during_setup
                if (
                    event == "call"
                    and frame.f_code.co_name == selected
                    and frame.f_code.co_filename == str(path)
                ):
                    called_during_setup = True
                if callable(prior_profile):
                    prior_profile(frame, event, arg)

            try:
                if selected and can_profile:
                    sys.setprofile(record_entry)
                exec(compile(tree, str(path), "exec"), env, env)
            finally:
                if selected and can_profile:
                    sys.setprofile(prior_profile)
            result = None
            actual_entry = ""
            if selected and not callable(env.get(selected)):
                raise ValueError(f"Plotting entry {selected!r} is not a callable in the source.")
            if selected and not can_profile:
                # A C profiler cannot be chained as a Python callback. Preserve
                # it and conservatively detect direct top-level builder calls.
                def top_level_call(node):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        return False
                    if _is_main_guard(node):
                        return False
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                        if node.func.id == selected:
                            return True
                    return any(top_level_call(child) for child in ast.iter_child_nodes(node))

                called_during_setup = top_level_call(tree)
            populated_script = not entry and any(_has_content(figure) for figure in capture.created)
            if capture.created and (not selected or called_during_setup or populated_script):
                if selected:
                    if called_during_setup:
                        warnings.append(
                            "Top-level code already created a figure; the plotting "
                            "function was not invoked again."
                        )
                    else:
                        warnings.append(
                            "Top-level plotting code created a figure; the "
                            "automatically detected helper was not invoked."
                        )
            elif selected:
                function = env.get(selected)
                result = _call(function, supplied, external, env)
                actual_entry = selected
            figure = capture.select(result, figure_index)
    for operation, count in capture.outputs.items():
        warnings.append(f"Suppressed {count} {operation}() call(s) while capturing the figure.")
    if len(capture.created) > 1 and figure_index is None:
        warnings.append(
            f"The source created {len(capture.created)} figures; "
            "the returned figure or the last populated figure was selected."
        )
    return BuildResult(figure, actual_entry, warnings, len(capture.created))


def callable_source(func) -> tuple[str, dict[str, Any], str]:
    """Extract a callable and the globals/nonlocals required to run its source.

    Same-module helper functions are included recursively. Imported modules and
    importable library callables become ordinary import statements. Referenced
    data stays in the returned namespace, never in generated source. This is
    intentionally selective: unrelated module globals are not collected.
    """
    if not inspect.isfunction(func):
        raise TypeError("Pass a Python function, or pass its plotting source as text.")
    if inspect.iscoroutinefunction(func):
        raise TypeError("Async plotting functions are not supported; use a normal def.")
    root = func
    filename = inspect.getsourcefile(root) or inspect.getfile(root)
    namespace: dict[str, Any] = {}
    imports: list[str] = []
    definitions: list[str] = []
    aliases: list[str] = []
    visited: set[int] = set()
    emitted: set[int] = set()
    pending_aliases: dict[int, list[str]] = {}
    bindings: dict[str, Any] = {}

    def bind(name, value):
        if name in bindings and bindings[name] is not value:
            # Two helper closures with the same free name but distinct values
            # cannot be flattened faithfully into a single module namespace.
            raise ValueError(
                f"Callable helpers contain conflicting runtime bindings for {name!r}. "
                "Pass a standalone source function with explicit parameters."
            )
        bindings[name] = value

    def source_of(function):
        try:
            text = textwrap.dedent(inspect.getsource(function))
        except (OSError, TypeError) as error:
            raise ValueError(
                "Python source is unavailable for this callable (common in interactive "
                "sessions). Pass the plotting source as text instead."
            ) from error
        parsed = ast.parse(text)
        if not any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            for node in parsed.body
        ):
            raise ValueError(
                "The callable must have a named def; pass its plotting source as text."
            )
        if any(isinstance(node, ast.Nonlocal) for node in ast.walk(parsed)):
            raise ValueError(
                "A callable with nonlocal writes cannot be detached from its closure. "
                "Pass source with explicit data parameters instead."
            )
        # Reapplying decorators may invoke unrelated code or duplicate an
        # already-applied wrapper. Require an ordinary source definition.
        first = next(
            node
            for node in parsed.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        )
        if first.decorator_list:
            raise ValueError(
                "Decorated callables need an explicit standalone source function; "
                "pass plotting source as text to preserve decorator behavior."
            )
        return text

    def dependency(name, value):
        bind(name, value)
        if isinstance(value, ModuleType):
            statement = f"import {value.__name__} as {name}"
            if statement not in imports:
                imports.append(statement)
            return
        if inspect.isfunction(value) and value.__module__ == root.__module__:
            include(value)
            if name != value.__name__:
                alias = f"{name} = {value.__name__}"
                if alias not in aliases:
                    aliases.append(alias)
                    if id(value) in emitted:
                        definitions.append(alias)
                    else:
                        pending_aliases.setdefault(id(value), []).append(alias)
            return
        module = getattr(value, "__module__", None)
        original_name = getattr(value, "__name__", None)
        if (
            (inspect.isfunction(value) or inspect.isbuiltin(value) or inspect.isclass(value))
            and module
            and module not in {"__main__", root.__module__}
            and original_name
            and original_name.isidentifier()
            and "<locals>" not in getattr(value, "__qualname__", "")
        ):
            statement = f"from {module} import {original_name} as {name}"
            if statement not in imports:
                imports.append(statement)
            return
        namespace[name] = value

    def include(function):
        if id(function) in visited:
            return
        visited.add(id(function))
        text = source_of(function)
        closure = inspect.getclosurevars(function)
        dependencies = dict(closure.globals)
        dependencies.update(closure.nonlocals)
        # Defaults and annotations are not bytecode global reads. Collect their
        # free names from source so definitions with np.nan or CONSTANT defaults
        # can be reconstructed as well.
        function_globals = function.__globals__
        parsed = ast.parse(text)
        current = next(node for node in parsed.body if isinstance(node, ast.FunctionDef))
        positional_defaults = list(function.__defaults__ or ())
        keyword_defaults = function.__kwdefaults__ or {}
        defaults_changed = False
        for index, expression in enumerate(current.args.defaults):
            if not _literal(expression) and not _deterministic_default(
                expression, function_globals, positional_defaults[index]
            ):
                name = f"_pyfigedit_default_{function.__name__}_{index}"
                namespace[name] = positional_defaults[index]
                current.args.defaults[index] = ast.Name(id=name, ctx=ast.Load())
                defaults_changed = True
        for index, expression in enumerate(current.args.kw_defaults):
            if (
                expression is not None
                and not _literal(expression)
                and not _deterministic_default(
                    expression,
                    function_globals,
                    keyword_defaults[current.args.kwonlyargs[index].arg],
                )
            ):
                argname = current.args.kwonlyargs[index].arg
                name = f"_pyfigedit_default_{function.__name__}_{argname}"
                namespace[name] = keyword_defaults[argname]
                current.args.kw_defaults[index] = ast.Name(id=name, ctx=ast.Load())
                defaults_changed = True
        expressions = current.args.defaults + [
            value for value in current.args.kw_defaults if value is not None
        ]
        for expression in expressions:
            for node in ast.walk(expression):
                if isinstance(node, ast.Name) and node.id in function_globals:
                    dependencies.setdefault(node.id, function_globals[node.id])
        for name, value in dependencies.items():
            dependency(name, value)
        if defaults_changed:
            text = ast.unparse(ast.fix_missing_locations(parsed))
        definitions.append(text.rstrip())
        emitted.add(id(function))
        definitions.extend(pending_aliases.pop(id(function), []))

    try:
        include(root)
    except (OSError, TypeError) as error:
        raise ValueError(
            "Python source is unavailable for this callable. Pass plotting source as text instead."
        ) from error
    source = "from __future__ import annotations\n" + "\n".join(imports)
    if source:
        source += "\n\n"
    source += "\n\n".join(definitions)
    source += "\n"
    compile(source, filename, "exec")
    return source, namespace, filename


# Kept as ordinary Python in generated files; no PyFigEdit import is required.
_EXPORT_RUNTIME = """
_pyfigedit_unset = object()
_pyfigedit_missing_default = object()

def _pyfigedit_original_default(name):
    return globals().get(name, _pyfigedit_missing_default)

def _pyfigedit_choose_default(supplied, factory, parameter):
    if supplied is not _pyfigedit_unset:
        return supplied
    try:
        return factory()
    except NameError as error:
        raise ValueError("The original default for " + parameter +
                         " requires its original runtime context. Pass this argument explicitly.") from error

def _pyfigedit_require_default(value, parameter):
    if value is _pyfigedit_missing_default:
        raise ValueError("The captured default for " + parameter +
                         " is not embedded in this source. Pass this argument explicitly.")

def _pyfigedit_invoke(target, positional, keywords):
    import inspect as _inspect
    parameters = [p for p in _inspect.signature(target).parameters.values()
                  if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    positional = [parameters[i].default if value is _pyfigedit_unset else value
                  for i, value in enumerate(positional)]
    keywords = {key: value for key, value in keywords.items()
                if value is not _pyfigedit_unset}
    return target(*positional, **keywords)

def _pyfigedit_capture(builder):
    import matplotlib.pyplot as _plt
    from matplotlib.figure import Figure as _Figure
    from matplotlib.axes import Axes as _Axes
    _created = []
    _originals = []
    _init = _Figure.__init__
    def _figure_init(self, *args, **kwargs):
        _init(self, *args, **kwargs)
        _created.append(self)
    def _silent(*args, **kwargs):
        return None
    def _find(value):
        if isinstance(value, _Figure):
            return value
        if isinstance(value, _Axes):
            return value.figure
        if isinstance(value, dict):
            value = value.values()
        if isinstance(value, (tuple, list)) or type(value).__name__ == 'dict_values':
            for part in value:
                found = _find(part)
                if found is not None:
                    return found
        return None
    try:
        for owner, name, replacement in [
            (_Figure, '__init__', _figure_init), (_Figure, 'savefig', _silent),
            (_Figure, 'show', _silent), (_plt, 'show', _silent),
            (_plt, 'savefig', _silent), (_plt, 'close', _silent),
            (_plt, 'pause', _silent)]:
            _originals.append((owner, name, getattr(owner, name)))
            setattr(owner, name, replacement)
        result = builder()
        figure = _find(result)
        if figure is None and _created:
            figure = next((item for item in reversed(_created) if item.texts or any(
                axis.has_data() or axis.texts for axis in item.axes)), _created[-1])
        if figure is None:
            raise ValueError('The plotting source did not create or return a Matplotlib Figure.')
        edited = apply_pyfigedit(figure)
        return figure if edited is None else edited
    finally:
        for owner, name, original in reversed(_originals):
            setattr(owner, name, original)
"""


def _is_main_guard(node: ast.AST) -> bool:
    if not isinstance(node, ast.If):
        return False
    test = node.test
    return (
        isinstance(test, ast.Compare)
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and len(test.comparators) == 1
        and (
            (
                isinstance(test.left, ast.Name)
                and test.left.id == "__name__"
                and isinstance(test.comparators[0], ast.Constant)
                and test.comparators[0].value == "__main__"
            )
            or (
                isinstance(test.comparators[0], ast.Name)
                and test.comparators[0].id == "__name__"
                and isinstance(test.left, ast.Constant)
                and test.left.value == "__main__"
            )
        )
    )


def _script_inputs(source: str) -> list[str]:
    table = symtable.symtable(source, "figure.py", "exec")
    bound = {
        symbol.get_name()
        for symbol in table.get_symbols()
        if symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace()
    }
    referenced: set[str] = set()

    def visit(current):
        for symbol in current.get_symbols():
            if symbol.is_referenced() and symbol.is_global():
                referenced.add(symbol.get_name())
        for child in current.get_children():
            visit(child)

    visit(table)
    standard = set(dir(builtins)) | {
        "plt",
        "np",
        "pd",
        "__name__",
        "__file__",
        "__package__",
        "__builtins__",
    }
    needed = referenced - bound - standard
    ordered = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name) and node.id in needed and node.id not in ordered:
            ordered.append(node.id)
    return ordered


def _preload_nodes(source: str) -> list[ast.stmt]:
    imports = "import matplotlib.pyplot as plt\nimport numpy as np\n"
    if any(isinstance(node, ast.Name) and node.id == "pd" for node in ast.walk(ast.parse(source))):
        imports += "import pandas as pd\n"
    return ast.parse(imports).body


class _StringAnnotations(ast.NodeTransformer):
    """Keep exports pasteable mid-notebook without a future import."""

    def visit_arg(self, node):
        if node.annotation is not None:
            node.annotation = ast.Constant(value=ast.unparse(node.annotation))
        return node

    def visit_FunctionDef(self, node):
        self.generic_visit(node)
        if node.returns is not None:
            node.returns = ast.Constant(value=ast.unparse(node.returns))
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_AnnAssign(self, node):
        self.generic_visit(node)
        node.annotation = ast.Constant(value=ast.unparse(node.annotation))
        return node


def _literal(value):
    try:
        ast.literal_eval(value)
        return True
    except (ValueError, TypeError):
        return False


def _deterministic_default(expression, namespace, actual):
    """Retain small, unchanged NumPy/math defaults without replaying user loaders.

    This deliberately permits only literal arithmetic and a short list of pure
    module constructors/functions. A mutated array default stays captured.
    """
    pure_numpy = {
        "arange",
        "linspace",
        "logspace",
        "geomspace",
        "zeros",
        "ones",
        "full",
        "eye",
        "identity",
        "array",
        "asarray",
        "dtype",
    }
    pure_math = {
        "sqrt",
        "sin",
        "cos",
        "tan",
        "exp",
        "log",
        "log10",
        "log2",
        "radians",
        "degrees",
        "ceil",
        "floor",
        "fabs",
    }
    constants = {"pi", "e", "tau", "inf", "nan", "newaxis"}

    def module_name(node):
        if isinstance(node, ast.Name):
            value = namespace.get(node.id)
            if isinstance(value, ModuleType):
                return value.__name__
        return None

    def safe(node):
        if _literal(node):
            return True
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return safe(node.operand)
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
        ):
            return safe(node.left) and safe(node.right)
        if isinstance(node, ast.Attribute):
            return module_name(node.value) in {"numpy", "math"} and node.attr in constants
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            module = module_name(node.func.value)
            allowed = pure_numpy if module == "numpy" else pure_math if module == "math" else set()
            return (
                node.func.attr in allowed
                and all(safe(value) for value in node.args)
                and all(item.arg is not None and safe(item.value) for item in node.keywords)
            )
        return False

    if not safe(expression):
        return False
    import numbers

    import numpy as np

    if not isinstance(actual, (numbers.Number, np.ndarray)) and actual is not None:
        return False
    if isinstance(actual, np.ndarray) and (actual.size > 100_000 or actual.dtype.hasobject):
        return False
    nodes = list(ast.walk(expression))
    if len(nodes) > 2_000:
        return False
    for node in nodes:
        if isinstance(node, ast.Constant):
            value = node.value
            if isinstance(value, (int, float, complex)) and abs(value) > 100_000:
                return False
            if isinstance(value, (str, bytes)) and len(value) > 100_000:
                return False
        if isinstance(node, ast.Pow):
            return False
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if module_name(node.func.value) != "numpy":
                continue
            name = node.func.attr
            try:
                if name in {"zeros", "ones", "full", "eye", "identity"}:
                    shape = ast.literal_eval(node.args[0])
                    dimensions = shape if isinstance(shape, (tuple, list)) else [shape]
                    if name in {"eye", "identity"}:
                        columns = (
                            ast.literal_eval(node.args[1])
                            if len(node.args) > 1
                            else next(
                                (
                                    ast.literal_eval(item.value)
                                    for item in node.keywords
                                    if item.arg == "M"
                                ),
                                shape,
                            )
                        )
                        dimensions = [shape, columns]
                    size = 1
                    for dimension in dimensions:
                        if not isinstance(dimension, int) or dimension < 0:
                            return False
                        size *= dimension
                    if size > 100_000:
                        return False
                elif name == "arange":
                    numeric = [ast.literal_eval(value) for value in node.args[:3]]
                    start, stop, step = (
                        (0, numeric[0], 1)
                        if len(numeric) == 1
                        else (numeric[0], numeric[1], numeric[2] if len(numeric) > 2 else 1)
                    )
                    if not step or abs((stop - start) / step) > 100_000:
                        return False
                elif name in {"linspace", "logspace", "geomspace"}:
                    # Scalar endpoints keep result allocation bounded by num.
                    if any(
                        not isinstance(ast.literal_eval(value), numbers.Number)
                        for value in node.args[:2]
                    ):
                        return False
            except (ValueError, TypeError, IndexError, ZeroDivisionError):
                return False
    try:
        expected = eval(
            compile(ast.Expression(body=expression), "<plot default>", "eval"),
            {"__builtins__": {}},
            namespace,
        )
        if isinstance(actual, np.ndarray):
            return (
                isinstance(expected, np.ndarray)
                and actual.dtype == expected.dtype
                and np.array_equal(actual, expected, equal_nan=True)
            )
        return bool(np.array_equal(actual, expected, equal_nan=True))
    except (TypeError, ValueError, AttributeError, OverflowError, ZeroDivisionError, NameError):
        return False


class _CapturedDefaults(ast.NodeTransformer):
    """Absent captured defaults must not block explicit replacements or helpers."""

    def visit_FunctionDef(self, node):
        self.generic_visit(node)
        guards = []
        positional = node.args.posonlyargs + node.args.args
        names = positional[len(positional) - len(node.args.defaults) :]
        pairs = list(zip(names, node.args.defaults))
        pairs.extend(
            (arg, default)
            for arg, default in zip(node.args.kwonlyargs, node.args.kw_defaults)
            if default is not None
        )
        for arg, default in pairs:
            if isinstance(default, ast.Name) and default.id.startswith("_pyfigedit_default_"):
                replacement = ast.Call(
                    func=ast.Name(id="_pyfigedit_original_default", ctx=ast.Load()),
                    args=[ast.Constant(value=default.id)],
                    keywords=[],
                )
                if default in node.args.defaults:
                    node.args.defaults[node.args.defaults.index(default)] = replacement
                else:
                    node.args.kw_defaults[node.args.kw_defaults.index(default)] = replacement
                guards.extend(
                    ast.parse(
                        f"_pyfigedit_require_default({arg.arg}, {node.name + '.' + arg.arg!r})"
                    ).body
                )
        offset = (
            1
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            )
            else 0
        )
        node.body[offset:offset] = guards
        return node


def _source_names(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.alias):
            names.add(node.asname or node.name.split(".")[0])
    return names


class _RenameLayoutHelper(ast.NodeTransformer):
    def __init__(self, name):
        self.name = name

    def visit_FunctionDef(self, node):
        self.generic_visit(node)
        if node.name == "apply_pyfigedit":
            node.name = self.name
        return node

    def visit_Name(self, node):
        if node.id == "apply_pyfigedit":
            node.id = self.name
        return node


def _preserve_simple_source(source, tree, returns, helper_name):
    """Make narrow UTF-8 byte edits so authored spelling and comments survive.

    AST columns count UTF-8 bytes, including for Korean comments or identifiers
    before an inline return. Byte spans avoid corrupting those source lines.
    Annotations and shared future-import lines retain the AST fallback.
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign):
            return None
        if isinstance(node, ast.arg) and node.annotation is not None:
            return None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
            return None
    encoded = source.encode("utf-8")
    lines = encoded.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    newline = b"\r\n" if b"\r\n" in encoded else b"\n"
    edits = []
    for node in returns:
        value = node.value
        start = starts[value.lineno - 1] + value.col_offset
        end = starts[value.end_lineno - 1] + value.end_col_offset
        original = encoded[start:end]
        edits.append((start, end, helper_name.encode("ascii") + b"(" + original + b")"))
    for node in tree.body:
        if not (
            _is_main_guard(node)
            or (isinstance(node, ast.ImportFrom) and node.module == "__future__")
        ):
            continue
        first, last = node.lineno - 1, node.end_lineno - 1
        prefix = lines[first][: node.col_offset]
        suffix = lines[last][node.end_col_offset :].rstrip(b"\r\n")
        if prefix.strip() or (suffix.strip() and not suffix.lstrip().startswith(b"#")):
            return None
        # Keep a trailing authored comment even when its import/guard is omitted.
        replacement = prefix + suffix + newline if suffix.strip() else b""
        edits.append((starts[first], starts[last + 1], replacement))

    table = symtable.symtable(source, "figure.py", "exec")
    bound = {
        symbol.get_name()
        for symbol in table.get_symbols()
        if symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace()
    }
    def global_references(scope):
        for symbol in scope.get_symbols():
            if symbol.is_referenced() and symbol.is_global():
                yield symbol.get_name()
        for child in scope.get_children():
            yield from global_references(child)

    used = set(global_references(table))
    preload_text = []
    for name, statement in (
        ("plt", "import matplotlib.pyplot as plt"),
        ("np", "import numpy as np"),
        ("pd", "import pandas as pd"),
    ):
        if name in used and name not in bound:
            preload_text.append(statement.encode("ascii"))
    if preload_text:
        insertion = newline.join(preload_text) + newline + newline
        offset = 0
        if (
            tree.body
            and isinstance(tree.body[0], ast.Expr)
            and isinstance(tree.body[0].value, ast.Constant)
            and isinstance(tree.body[0].value.value, str)
        ):
            offset = starts[tree.body[0].end_lineno]
        edits.append((offset, offset, insertion))
    for start, end, replacement in sorted(edits, key=lambda edit: (edit[0], edit[1]), reverse=True):
        encoded = encoded[:start] + replacement + encoded[end:]
    return encoded.decode("utf-8")


def _simple_export(
    tree: ast.Module, source: str, entry: str, apply_text: str, helper_name="apply_pyfigedit"
):
    """Prefer ordinary readable Python when capture machinery is unnecessary."""
    if not entry:
        return None
    target = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == entry
    )
    output_names = {"show", "close", "savefig", "pause"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "matplotlib.pyplot":
            output_names.update(
                alias.asname or alias.name
                for alias in node.names
                if alias.name in {"show", "close", "savefig", "pause"}
            )
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in output_names:
                return None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in {"show", "close", "savefig", "pause"}:
                return None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.decorator_list or any(
                not _literal(default)
                for default in node.args.defaults
                + [value for value in node.args.kw_defaults if value is not None]
            ):
                return None
    statements = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            continue
        if _is_main_guard(node):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef)):
            statements.append(node)
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            statements.append(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and _literal(node.value):
            statements.append(node)
        else:
            return None

    # Only rewrite returns whose Figure identity is statically evident. Helpers'
    # returns are left untouched; ambiguous return types use runtime capture.
    figure_names = set()
    for node in ast.walk(target):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            called = node.value.func
            call_name = (
                called.attr
                if isinstance(called, ast.Attribute)
                else (called.id if isinstance(called, ast.Name) else "")
            )
            for assigned in node.targets:
                if call_name in {"figure", "Figure", "gcf"} and isinstance(assigned, ast.Name):
                    figure_names.add(assigned.id)
                if (
                    call_name in {"subplots", "subplot_mosaic"}
                    and isinstance(assigned, (ast.Tuple, ast.List))
                    and assigned.elts
                ):
                    first = assigned.elts[0]
                    if isinstance(first, ast.Name):
                        figure_names.add(first.id)
    returns = []

    def find_returns(node):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            if isinstance(child, ast.Return):
                returns.append(child)
            else:
                find_returns(child)

    find_returns(target)
    if not returns or any(
        not isinstance(node.value, ast.Name) or node.value.id not in figure_names
        for node in returns
    ):
        return None
    globals_needed = _script_inputs(source)
    comment = "# Standalone edited plot. Supply fresh data to the original function parameters.\n"
    if globals_needed:
        comment += "# Required runtime globals: " + ", ".join(globals_needed) + ".\n"
    if any(_is_main_guard(node) for node in tree.body):
        comment += "# Main-guard execution is omitted; call the function explicitly.\n"
    preserved = _preserve_simple_source(source, tree, returns, helper_name)
    if preserved is not None:
        separator = "\r\n" if "\r\n" in preserved else "\n"
        if not preserved.endswith(("\n", "\r")):
            preserved += separator
        return comment + preserved + separator + apply_text + "\n"
    comment += "# Source formatting/comments were normalized for this export.\n"
    for node in returns:
        node.value = ast.Call(
            func=ast.Name(id=helper_name, ctx=ast.Load()), args=[node.value], keywords=[]
        )
    # Preserve the source module docstring before adding its optional preloads.
    docstring = []
    if (
        statements
        and isinstance(statements[0], ast.Expr)
        and isinstance(statements[0].value, ast.Constant)
        and isinstance(statements[0].value.value, str)
    ):
        docstring = [statements.pop(0)]
    module = ast.Module(body=docstring + _preload_nodes(source) + statements, type_ignores=[])
    module = _StringAnnotations().visit(module)
    return comment + ast.unparse(ast.fix_missing_locations(module)) + "\n\n" + apply_text + "\n"


def export_source(
    source: str, entry: str, apply_code: str, *, arguments: dict | None = None
) -> str:
    """Return standalone Python with a builder that returns the edited Figure.

    Original output calls are suppressed, including authored save destinations.
    Call the generated function and then explicitly show/save its returned Figure.
    Input arrays, database connections and credentials are never serialized from
    ``arguments``. Nonliteral defaults are deferred until the builder is called.
    Ordinary builders retain authored text through narrow return edits. Complex
    scripts/defaults and unsupported text layouts use normalized Python syntax;
    their comments and original formatting may not survive the export.
    """
    tree = ast.parse(source)
    apply_tree = ast.parse(apply_code)
    if not any(
        isinstance(node, ast.FunctionDef) and node.name == "apply_pyfigedit"
        for node in apply_tree.body
    ):
        raise ValueError("apply_code must define apply_pyfigedit(fig).")
    functions = {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    if entry and entry not in functions:
        raise ValueError(f"Plotting entry {entry!r} was not found in the source.")
    if entry and isinstance(functions[entry], ast.AsyncFunctionDef):
        raise ValueError("Async plotting functions cannot be exported.")

    helper_name = "apply_pyfigedit"
    authored_names = _source_names(tree)
    if helper_name in authored_names:
        occupied = authored_names | _source_names(apply_tree)
        helper_name = "_pyfigedit_apply_layout"
        suffix = 2
        while helper_name in occupied:
            helper_name = f"_pyfigedit_apply_layout_{suffix}"
            suffix += 1
        apply_tree = _RenameLayoutHelper(helper_name).visit(apply_tree)

    apply_tree.body = [
        node
        for node in apply_tree.body
        if not (isinstance(node, ast.ImportFrom) and node.module == "__future__")
    ]
    apply_tree = _StringAnnotations().visit(apply_tree)
    apply_text = ast.unparse(ast.fix_missing_locations(apply_tree))
    simple = _simple_export(ast.parse(source), source, entry, apply_text, helper_name)
    if simple is not None:
        compile(simple, "edited_figure.py", "exec")
        return simple

    construction = _preload_nodes(source)
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            continue
        if _is_main_guard(node):
            if not entry:
                construction.extend(node.body)
            continue
        if entry and not isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)
        ):
            # A module-level call to this builder already belongs to the script
            # form; never call it a second time in the exported function form.
            if any(
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Name)
                and child.func.id == entry
                for child in ast.walk(node)
            ):
                continue
        construction.append(node)

    # Captured objects belong to the original Python session. A missing object
    # may only be diagnosed when its default is actually used, never while an
    # explicitly supplied replacement is being installed.
    tree = _CapturedDefaults().visit(tree)

    if entry:
        original = functions[entry]
        # Parse a copy before changing defaults: original definitions retain them.
        signature = ast.parse(ast.unparse(original)).body[0].args
        for defaults in (signature.defaults, signature.kw_defaults):
            for index, value in enumerate(defaults):
                if value is None:
                    continue
                try:
                    ast.literal_eval(value)
                except (ValueError, TypeError):
                    defaults[index] = ast.Name(id="_pyfigedit_unset", ctx=ast.Load())
        # Defining the inner function must not evaluate a loader/default when
        # the caller has explicitly supplied this parameter to the wrapper.
        parameters = original.args.posonlyargs + original.args.args
        pairs = list(
            zip(parameters[len(parameters) - len(original.args.defaults) :], original.args.defaults)
        )
        pairs.extend(
            (arg, default)
            for arg, default in zip(original.args.kwonlyargs, original.args.kw_defaults)
            if default is not None
        )
        for arg, default in pairs:
            if _literal(default):
                continue
            replacement = ast.Call(
                func=ast.Name(id="_pyfigedit_choose_default", ctx=ast.Load()),
                args=[
                    ast.Subscript(
                        value=ast.Name(id="_pyfigedit_supplied", ctx=ast.Load()),
                        slice=ast.Constant(value=arg.arg),
                        ctx=ast.Load(),
                    ),
                    ast.Lambda(
                        args=ast.arguments(
                            posonlyargs=[],
                            args=[],
                            vararg=None,
                            kwonlyargs=[],
                            kw_defaults=[],
                            kwarg=None,
                            defaults=[],
                        ),
                        body=default,
                    ),
                    ast.Constant(value=entry + "." + arg.arg),
                ],
                keywords=[],
            )
            if default in original.args.defaults:
                original.args.defaults[original.args.defaults.index(default)] = replacement
            else:
                original.args.kw_defaults[original.args.kw_defaults.index(default)] = replacement
        positional = [arg.arg for arg in signature.posonlyargs + signature.args]
        positional_code = (
            "[" + ", ".join("_pyfigedit_supplied[" + repr(name) + "]" for name in positional) + "]"
        )
        if signature.vararg:
            positional_code += " + list(_pyfigedit_supplied[" + repr(signature.vararg.arg) + "])"
        keywords_code = (
            "{"
            + ", ".join(
                repr(arg.arg) + ": _pyfigedit_supplied[" + repr(arg.arg) + "]"
                for arg in signature.kwonlyargs
            )
            + "}"
        )
        if signature.kwarg:
            keywords_code = (
                "dict("
                + keywords_code
                + ", **_pyfigedit_supplied["
                + repr(signature.kwarg.arg)
                + "])"
            )
        construction.extend(
            ast.parse(f"return _pyfigedit_invoke({entry}, {positional_code}, {keywords_code})").body
        )
        name = entry
        docstring = ast.get_docstring(original)
    else:
        names = _script_inputs(source)
        signature = ast.arguments(
            posonlyargs=[],
            args=[ast.arg(arg=name) for name in names],
            vararg=None,
            kwonlyargs=[],
            kw_defaults=[],
            kwarg=None,
            defaults=[],
        )
        name = "make_figure"
        docstring = ast.get_docstring(tree)

    construct = ast.FunctionDef(
        name="_pyfigedit_construct",
        args=ast.arguments(
            posonlyargs=[],
            args=[],
            vararg=None,
            kwonlyargs=[],
            kw_defaults=[],
            kwarg=None,
            defaults=[],
        ),
        body=construction or [ast.Pass()],
        decorator_list=[],
    )
    body: list[ast.stmt] = []
    if docstring:
        body.append(ast.Expr(value=ast.Constant(value=docstring)))
    if entry:
        parameter_names = [
            arg.arg for arg in signature.posonlyargs + signature.args + signature.kwonlyargs
        ]
        if signature.vararg:
            parameter_names.append(signature.vararg.arg)
        if signature.kwarg:
            parameter_names.append(signature.kwarg.arg)
        body.extend(
            ast.parse(
                "_pyfigedit_supplied = {"
                + ", ".join(repr(name) + ": " + name for name in parameter_names)
                + "}"
            ).body
        )
    body.extend(
        [
            construct,
            ast.Return(
                value=ast.Call(
                    func=ast.Name(id="_pyfigedit_capture", ctx=ast.Load()),
                    args=[ast.Name(id="_pyfigedit_construct", ctx=ast.Load())],
                    keywords=[],
                )
            ),
        ]
    )
    wrapper = ast.FunctionDef(name=name, args=signature, body=body, decorator_list=[], returns=None)
    module_docstring = ast.get_docstring(tree)
    header = repr(module_docstring) + "\n\n" if module_docstring else ""
    header += (
        "# Standalone PyFigEdit export. Original show/close/savefig calls are suppressed.\n"
        "# Call the builder, then explicitly show or save its returned Figure.\n"
        "# Supply fresh runtime data to the original parameters; no input data is embedded.\n"
        "# Complex source is normalized; original comments/formatting may not be retained.\n\n"
    )
    globals_needed = _script_inputs(source)
    captured_defaults = [name for name in globals_needed if name.startswith("_pyfigedit_default_")]
    globals_needed = [name for name in globals_needed if name not in captured_defaults]
    if entry and globals_needed:
        header += "# Required runtime globals: " + ", ".join(globals_needed) + ".\n\n"
    if entry and captured_defaults:
        header += (
            "# Captured default data is omitted; supply replacement arguments when needed.\n\n"
        )
    runtime = _EXPORT_RUNTIME.replace(
        "edited = apply_pyfigedit(figure)", f"edited = {helper_name}(figure)"
    )
    result = header + apply_text + "\n\n" + runtime.strip() + "\n\n"
    wrapper = _StringAnnotations().visit(wrapper)
    result += ast.unparse(ast.fix_missing_locations(wrapper)) + "\n"
    compile(result, "edited_figure.py", "exec")
    return result
