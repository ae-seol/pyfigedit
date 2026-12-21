"""Append a readable, optional example call without serializing runtime arrays."""

from __future__ import annotations

import ast
import keyword
from pathlib import Path
from textwrap import indent

from .inputs import is_reference


class _Inputs:
    """Emit short loader statements for the files actually bound in the worker."""

    def __init__(self, bindings, reserved):
        self.bindings = bindings
        self.used = set(bindings) | set(reserved)
        self.imports = {}
        self.statements = []
        self.archives = {}
        self.external = []

    def fresh(self, name):
        while name in self.used:
            name += "_"
        self.used.add(name)
        return name

    def library(self, module):
        if module not in self.imports:
            self.imports[module] = self.fresh(
                {
                    "numpy": "_np",
                    "pandas": "_pd",
                    "json": "_json",
                    "PIL.Image": "_Image",
                    "pathlib": "_paths",
                }[module]
            )
        return self.imports[module]

    def variable(self, key):
        kind, *extra = self.bindings.get(key, ["external"])
        if kind == "external":
            if not key.isidentifier() or keyword.iskeyword(key):
                raise ValueError("Unusable Python reference")
            if key not in self.external:
                self.external.append(key)
            return key
        if kind == "folder":
            return f"{self.library('pathlib')}.Path.cwd()"
        if kind == "files":
            paths = self.library("pathlib")
            return f"{{_name: str({paths}.Path(_name).resolve()) for _name in {extra[0]!r}}}"
        filename = extra[0]
        literal = repr(filename)
        ext = Path(filename).suffix.lower()
        if kind == "path":
            return f"str({self.library('pathlib')}.Path({literal}).resolve())"
        if kind == "archive":
            if filename not in self.archives:
                target = self.archives[filename] = self.fresh("_arrays")
                pack = self.fresh("_archive")
                self.statements.extend(
                    [
                        f"with {self.library('numpy')}.load({literal}, allow_pickle=False) as {pack}:",
                        f"    {target} = {{k: {pack}[k] for k in {pack}.files}}",
                    ]
                )
            suffix = f"[{extra[1]!r}]" if len(extra) > 1 else ""
            return self.archives[filename] + suffix
        if kind == "image":
            name = self.fresh("_image")
            pixels = self.fresh("_pixels")
            self.statements.extend(
                [
                    f"with {self.library('PIL.Image')}.open({literal}) as {name}:",
                    f"    {pixels} = {self.library('numpy')}.asarray({name}).copy()",
                ]
            )
            return pixels
        if kind == "table":
            sep = ", sep='\\t'" if ext == ".tsv" else ""
            return f"{self.library('pandas')}.read_csv({literal}{sep})"
        if kind == "array":
            np = self.library("numpy")
            if ext == ".npy":
                return f"{np}.load({literal}, allow_pickle=False)"
            sep = {".csv": ",", ".tsv": "\t"}.get(ext)
            suffix = "" if sep is None else f", delimiter={sep!r}"
            return f"{np}.loadtxt({literal}{suffix})"
        if kind == "json":
            js, paths = self.library("json"), self.library("pathlib")
            return f"{js}.loads({paths}.Path({literal}).read_text(encoding='utf-8-sig'))"
        raise ValueError("Unknown input kind")


def with_call(function, arguments, bindings):
    """Use the public signature of a generated def, without executing its body."""
    target = ast.parse(function).body[0]
    signature = target.args
    pos = signature.posonlyargs + signature.args
    all_args = pos + signature.kwonlyargs
    defaults = (
        [None] * (len(pos) - len(signature.defaults)) + signature.defaults + signature.kw_defaults
    )
    inputs = _Inputs(bindings, [target.name, *(param.arg for param in all_args)])
    provided = dict(arguments)
    parts = []
    pending = []
    cache = {}

    def reference(name):
        if name not in cache:
            expr = inputs.variable(name)
            if name in bindings and bindings[name][0] in {"array", "table", "json", "files"}:
                local = inputs.fresh("_" + name)
                inputs.statements.append(f"{local} = {expr}")
                expr = local
            cache[name] = expr
        return cache[name]

    def explicit(value):
        return reference(value[1:]) if is_reference(value) else repr(value)

    for i, (param, default) in enumerate(zip(all_args, defaults)):
        name = param.arg
        if name in provided:
            expr = explicit(provided.pop(name))
        elif name in bindings or default is None:
            expr = reference(name)
        else:
            if i < len(signature.posonlyargs):
                pending.append(ast.unparse(default))
            continue
        if i < len(signature.posonlyargs):
            parts.extend(pending)
            pending.clear()
            parts.append(expr)
        else:
            parts.append(f"{name}={expr}")
    if signature.kwarg and provided:
        members = ", ".join(f"{k!r}: {explicit(v)}" for k, v in provided.items())
        parts.append("**{" + members + "}")
    if target.name in inputs.external:
        raise ValueError("A runtime name collides with the plotting function")
    line = f"fig = {target.name}(" + ", ".join(parts) + ")"
    if len(line) > 94:
        line = f"fig = {target.name}(\n    " + ",\n    ".join(parts) + ",\n)"
    body = [f"import {module} as {alias}" for module, alias in inputs.imports.items()]
    if inputs.external:
        body.append("# Supply the original Python variables: " + ", ".join(inputs.external))
    body.extend([*inputs.statements, line, '# fig.savefig("figure.pdf")'])
    script = (
        function.rstrip()
        + '\n\n\nif __name__ == "__main__":\n'
        + indent("\n".join(body), "    ")
        + "\n"
    )
    compile(script, "edited_call.py", "exec")
    return script, inputs.external


def include_call(code, document, result):
    """Add the opt-in call mode, preserving normal copy modes on exotic code."""
    value, external = None, []
    if code.get("function"):
        try:
            value, external = with_call(code["function"], document["arguments"], result["bindings"])
        except (SyntaxError, ValueError, TypeError, KeyError, RecursionError):
            pass
    return {**code, "runnable": value, "variables": external}
