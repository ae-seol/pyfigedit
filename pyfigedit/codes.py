"""Generate Python for a module, one pasteable def, a compact form or a layout."""

from __future__ import annotations

import ast
import symtable
import pprint
from textwrap import indent
from copy import deepcopy

from .artists import generate_code
from .presentation import clean_edits
from .source import _literal, _script_inputs, _source_names, export_source


def _fresh(name, used):
    while name in used:
        name += "_"
    used.add(name)
    return name


def _docstring(node):
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _outer_returns(node):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.Return):
            yield child
        elif not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            yield from _outer_returns(child)


def _simple_body(module, target, program):
    """Keep an ordinary plot readable, with native drawing statements first.

    Avoid moving module imports into a scope where a local variable shadows
    them, even in closures or nested loaders. Fall back to a scope-preserving
    builder for scripts, capture helpers and other non-trivial functions.
    """
    if (
        not target.body
        or not isinstance(target.body[-1], ast.Return)
        or sum(1 for _ in _outer_returns(target)) != 1
        or not isinstance(target.body[-1].value, ast.Call)
    ):
        return None
    last = target.body[-1].value
    if not isinstance(last.func, ast.Name):
        return None
    helper = next(
        (n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == last.func.id), None
    )
    if (
        helper is None
        or helper is target
        or not helper.name.startswith(("apply_pyfigedit", "_pyfigedit_apply_layout"))
    ):
        return None
    if any(isinstance(n, (ast.Global, ast.Nonlocal)) for n in ast.walk(module)):
        return None
    table = symtable.symtable(program, "edited.py", "exec")
    scope = table.lookup(target.name).get_namespace()
    external = {name for name in table.get_identifiers() if name != target.name}
    if set(scope.get_locals()) & external:
        return None
    if any(isinstance(n, ast.Name) and n.id == target.name for n in ast.walk(module)):
        return None
    parts = [n for n in module.body if n is not target and n is not helper and not _docstring(n)]
    first = int(_docstring(target.body[0]))
    return [*target.body[:first], *parts, *target.body[first:-1], helper, target.body[-1]]


def one_function(program, entry):
    """Return a single public def with isolated helper names.

    The code remains ordinary static Python. No eval, exec, serialized figure
    or source string is needed when the caller pastes and runs this function.
    """
    module = ast.parse(program)
    target = next(
        n for n in reversed(module.body) if isinstance(n, ast.FunctionDef) and n.name == entry
    )
    wrapper = ast.parse("def build(): pass").body[0]
    wrapper.name = entry
    wrapper.args = signature = deepcopy(target.args)
    wrapper.returns = deepcopy(target.returns)
    # A script already takes its data as arguments. For captured names in a
    # function expose keyword-only inputs instead of serializing live values.
    args = signature.posonlyargs + signature.args
    original_kw = list(signature.kwonlyargs)
    declared = {n.arg for n in args + original_kw + [signature.vararg, signature.kwarg] if n}
    forced_global = {s for n in ast.walk(module) if isinstance(n, ast.Global) for s in n.names}
    extras = [
        s
        for s in _script_inputs(program)
        if s not in declared | forced_global and not s.startswith("_pyfigedit_")
    ]
    for name in extras:
        signature.kwonlyargs.append(ast.arg(arg=name))
        signature.kw_defaults.append(None)
    defaults = list(zip(args[len(args) - len(signature.defaults) :], signature.defaults))
    defaults += list(zip(signature.kwonlyargs, signature.kw_defaults))
    dynamic = set()
    for param, value in defaults:
        if value is None or _literal(value):
            continue
        if not isinstance(value, ast.Name) or value.id != "_pyfigedit_unset":
            raise ValueError("Unsupported standalone default")
        dynamic.add(param.arg)
    if dynamic:
        for terms in (signature.defaults, signature.kw_defaults):
            for i, value in enumerate(terms):
                if isinstance(value, ast.Name) and value.id == "_pyfigedit_unset":
                    terms[i] = ast.Constant(value=Ellipsis)
    simple = None if dynamic or extras else _simple_body(module, target, program)
    if simple:
        wrapper.body = simple
    else:
        # A private function scope isolates the module from the public
        # signature. This also preserves global helper names between figures
        # copied into a shared Jupyter notebook.
        used = _source_names(module) | declared | set(extras)
        factory = _fresh("_figure_builder", used)
        draw = _fresh("_draw_figure", used)
        missing = _fresh("_omitted", used)
        build = ast.parse(f"def {factory}(): pass").body[0]
        get = entry + (", _pyfigedit_unset" if dynamic else "")
        build.body = [n for n in module.body if not _docstring(n)]
        build.body += ast.parse(f"return {get}").body
        wrapper.body = ([deepcopy(target.body[0])] if _docstring(target.body[0]) else []) + [build]
        unpack = draw + (f", {missing}" if dynamic else "")
        wrapper.body += ast.parse(f"{unpack} = {factory}()").body

        def supply(param):
            name = param.arg
            return f"({missing} if {name} is ... else {name})" if name in dynamic else name

        forwarded = [supply(a) for a in args]
        if signature.vararg:
            forwarded.append("*" + signature.vararg.arg)
        forwarded.extend(n.arg + "=" + supply(n) for n in original_kw)
        if signature.kwarg:
            forwarded.append("**" + signature.kwarg.arg)
        wrapper.body += ast.parse(f"return {draw}(" + ", ".join(forwarded) + ")").body
    result = ast.unparse(ast.fix_missing_locations(wrapper)) + "\n"
    compile(result, "edited_function.py", "exec")
    return result, extras


def _wrapped_mapping(node, raw, prefix, width=96):
    """Wrap a generated dict, retaining literal spelling, order and all escapes."""

    def segment(value):
        return raw[value.col_offset : value.end_col_offset].decode("utf8")

    if not node.keys or None in node.keys:
        return segment(node)
    pad = prefix + "    "
    lines = ["{"]
    row = []
    nested = any(isinstance(v, ast.Dict) for v in node.values)
    for key, value in zip(node.keys, node.values):
        label = segment(key) + ": "
        rendered = segment(value)
        if isinstance(value, ast.Dict) and len(pad + label + rendered) >= width:
            rendered = _wrapped_mapping(value, raw, pad, width)
        pair = label + rendered + ","
        if row and (nested or len(pad + " ".join([*row, pair])) > width):
            lines.append(pad + " ".join(row))
            row = []
        row.append(pair)
    lines.extend([pad + " ".join(row), prefix + "}"])
    return "\n".join(lines)


def _readable(program):
    """Reflow long edit literals only in our own helper after ast.unparse.

    One short record per object keeps a notebook copy easy to adjust.  Work on
    the original UTF-8 byte spans, including when a label has non-ASCII text.
    Never unparse the user's module: it can contain meaningful comments.
    """
    if not program:
        return program
    lines = program.split("\n")
    if not any(len(line) > 96 and "{" in line for line in lines):
        return program
    tree = ast.parse(program)
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef) or not (
            fn.name == "apply_pyfigedit" or fn.name.startswith("_pyfigedit_apply_layout")
        ):
            continue
        portable = (
            ast.get_docstring(fn)
            == "Apply the saved presentation changes without altering plotted data."
        )
        compact = (
            len(fn.body) == 3
            and isinstance(fn.body[0], ast.ImportFrom)
            and fn.body[0].module == "pyfigedit"
            and fn.body[0].names[0].name == "apply_layout"
            and isinstance(fn.body[1], ast.Assign)
            and isinstance(fn.body[1].value, ast.Dict)
            and isinstance(fn.body[2], ast.Return)
        )
        if not (portable or compact):
            continue
        for stmt in fn.body:
            if not isinstance(stmt, (ast.Expr, ast.Assign)) or stmt.lineno != stmt.end_lineno:
                continue
            i = stmt.lineno - 1
            if len(lines[i]) <= 96 or "{" not in lines[i]:
                continue
            literal = next((n for n in ast.walk(stmt) if isinstance(n, ast.Dict)), None)
            if literal is None:
                continue
            raw = lines[i].encode("utf8")
            prefix = raw[: stmt.col_offset].decode("utf8")
            if prefix.strip():
                continue
            lines[i] = (
                raw[: literal.col_offset].decode("utf8")
                + _wrapped_mapping(literal, raw, prefix)
                + raw[literal.end_col_offset :].decode("utf8")
            )
    return "\n".join(lines)


def _paste(program, name, saved, fallback, extras):
    """Preserve authored Python, including comments, for ordinary Figure builders."""
    if not fallback or extras:
        return fallback
    mod = ast.parse(program)
    target = next((n for n in mod.body if isinstance(n, ast.FunctionDef) and n.name == name), None)
    if target is None or not _simple_body(mod, target, program):
        return fallback
    last = target.body[-1]
    call = last.value
    if len(call.args) != 1 or not isinstance(call.args[0], ast.Name):
        return fallback
    lines = program.splitlines(keepends=True)
    if last.lineno == target.lineno or lines[last.lineno-1][:last.col_offset].strip():
        return fallback
    arg = call.args[0].id
    pad = lines[last.lineno-1][:last.col_offset]
    prefix = next((n for n in target.body if not _docstring(n)), last)
    first = min([prefix.lineno, *(d.lineno for d in getattr(prefix, "decorator_list", []))]) - 1
    dependencies = []
    for node in mod.body:
        if node is target or _docstring(node) or getattr(node, "name", "") == call.func.id:
            continue
        if node.lineno == target.lineno or node.end_lineno == target.end_lineno:
            return fallback
        dependencies.append(ast.get_source_segment(program, node))
    if dependencies:
        dependencies.append("")
    body = "".join(lines[target.lineno-1:first]) + indent("\n".join(dependencies), pad)
    body += "".join(lines[first:last.lineno-1])
    if saved:
        used = _source_names(mod)
        apply = _fresh("_apply_layout", used)
        layout = _fresh("_layout", used)
        body += pad + f"from pyfigedit import apply_layout as {apply}\n"
        values = pprint.pformat(saved, width=87, sort_dicts=False, compact=True)
        body += indent(f"{layout} = {values}\n", pad)
        arg = f"{apply}({arg}, {layout})"
    tail = lines[last.end_lineno-1].encode("utf8")[last.end_col_offset:].decode("utf8").rstrip()
    body += pad + f"return {arg}" + tail + "\n"
    try:
        compile(body, "edited_function.py", "exec")
    except SyntaxError:
        return fallback
    return body


def versions(doc, entry, edits, nodes):
    """All copy/export modes, also usable after an editor session closes."""
    edits = clean_edits(edits)
    keys = set(edits)
    keys.update(p["panel"] for p in edits.values() if isinstance(p.get("panel"), str))
    anchors = {k: v for k, v in doc.get("anchors", {}).items() if k in keys}
    layout = generate_code(edits, nodes=nodes, anchors=anchors)
    edited = export_source(doc["source"], entry, layout, arguments=doc["arguments"])
    name = entry or "make_figure"
    try:
        function, extra = one_function(edited, name)
    except (ValueError, SyntaxError, StopIteration, KeyError, RecursionError):
        # E.g. a module-level star import isn't legal in a function body.
        function, extra = None, []
    saved = {"edits": edits, "anchors": anchors} if anchors else edits
    snippet = (
        "def apply_pyfigedit(fig):\n    from pyfigedit import apply_layout\n"
        "    settings = " + repr(saved) + "\n    return apply_layout(fig, settings)\n"
    )
    compact = export_source(doc["source"], entry, snippet, arguments=doc["arguments"])
    compact = compact.replace("# Standalone edited plot.", "# Edited plot. Requires PyFigEdit.", 1)
    compact = compact.replace("# Standalone PyFigEdit export.", "# Requires PyFigEdit.", 1)
    try:
        compact_function, compact_extra = one_function(compact, name)
    except (ValueError, SyntaxError, StopIteration, KeyError, RecursionError):
        compact_function, compact_extra = None, []
    return {
        "paste": _paste(compact, name, saved, _readable(compact_function), compact_extra),
        "layout": _readable(layout),
        "edited": _readable(edited),
        "entry": name,
        "function": _readable(function),
        "extra": extra,
        "compact": _readable(compact),
        "compact_function": _readable(compact_function),
        "compact_extra": compact_extra,
    }
