"""Resolve temporary inputs in the worker, never in the HTTP process."""

from __future__ import annotations

import ast
import builtins
import json
import keyword
import re
import symtable
import zipfile
from pathlib import Path

from .workspace import MAX_BYTES


def notebook_source(path, cells):
    """Extract only reviewed Python cells. Numbers match File → Open in the editor."""
    if not isinstance(cells, (list, tuple)) or not cells:
        raise ValueError("Select reviewed notebook cells, numbered from 1 including Markdown.")
    if any(type(i) is not int or i < 1 for i in cells) or list(cells) != sorted(set(cells)):
        raise ValueError("Use distinct positive cell numbers in notebook order.")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Notebook exceeds the input size limit.")
    book = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(book, dict) or book.get("nbformat") != 4 or not isinstance(book.get("cells"), list):
        raise ValueError("Choose a Jupyter notebook in format 4.")
    meta = book.get("metadata") or {}
    if not isinstance(meta, dict) or any(
        not isinstance(meta.get(key) or {}, dict) for key in ("language_info", "kernelspec")
    ):
        raise ValueError("Invalid notebook metadata.")
    for key, field in (("language_info", "name"), ("kernelspec", "language")):
        lang = (meta.get(key) or {}).get(field)
        if lang and not re.fullmatch(r"python(?:\d+(?:\.\d+)*)?", str(lang), re.I):
            raise ValueError("Only Python notebooks are supported.")
    parts = []
    for i in cells:
        row = book["cells"][i - 1] if i <= len(book["cells"]) else None
        if not isinstance(row, dict) or row.get("cell_type") != "code":
            raise ValueError(f"Cell {i} is not a code cell. Count from 1 including Markdown.")
        text = row.get("source")
        if isinstance(text, list) and all(isinstance(line, str) for line in text):
            text = "".join(text)
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"No Python source in cell {i}.")
        lines = text.splitlines(keepends=True)
        # Preserve literals in multiline strings. Only skip a display magic
        # where the Python parser actually found invalid syntax.
        while True:
            try:
                tree = ast.parse("".join(lines), filename=f"Cell {i}")
                break
            except SyntaxError as exc:
                line = (exc.lineno or 1) - 1
                if line < len(lines) and lines[line].strip() == "%matplotlib inline":
                    lines[line] = "# " + lines[line]
                    continue
                raise ValueError(
                    f"Cell {i} needs plain Python. Check line {line + 1} for magics or syntax errors."
                ) from exc
        if any(isinstance(node, ast.Name) and node.id == "get_ipython" for node in ast.walk(tree)):
            raise ValueError(f"Cell {i} requires IPython. Use plain plotting cells or freeze a live Figure.")
        parts.append(f"# %% Cell {i}\n" + "".join(lines))
    return "\n\n".join(parts) + "\n"


AUTO = {
    ".webp": "image",
    ".npz": "archive",
    ".npy": "array",
    ".csv": "table",
    ".tsv": "table",
    ".txt": "array",
    ".dat": "array",
    ".json": "json",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".tiff": "image",
    ".tif": "image",
}


def _load(path, mode):
    import numpy as np

    ext = path.suffix.lower()
    if mode == "path":
        return str(path)
    if mode == "archive":
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_BYTES:
                raise ValueError("Uncompressed arrays exceed 512 MiB.")
        with np.load(path, allow_pickle=False) as values:
            return {key: values[key] for key in values.files}
    if mode == "array":
        if ext == ".npy":
            return np.load(path, allow_pickle=False)
        return np.loadtxt(path, delimiter={".csv": ",", ".tsv": "\t"}.get(ext))
    if mode == "table":
        try:
            import pandas as pd
        except ImportError:
            raise ImportError("Install pandas for tables or choose an array or a path.") from None
        return pd.read_csv(path, sep="\t" if ext == ".tsv" else ",")
    if mode == "json":
        return json.loads(path.read_text(encoding="utf-8-sig"))
    if mode == "image":
        from PIL import Image

        with Image.open(path) as im:
            return np.asarray(im).copy()
    raise ValueError("Unsupported input format.")


def _describe(value):
    import numpy as np

    if isinstance(value, np.ndarray):
        return f"{' × '.join(map(str, value.shape)) or '1'}  {value.dtype}"
    if type(value).__name__ in ("DataFrame", "Series"):
        return f"{type(value).__name__} {' × '.join(map(str, value.shape))}"
    if isinstance(value, (dict, list, tuple)):
        return f"{type(value).__name__} [{len(value)}]"
    return type(value).__name__


def is_reference(value):
    # MathText labels such as "$x$" and currency such as "$5" are literals.
    return isinstance(value, str) and value.startswith("$") and value[1:].isidentifier()


def source_globals(source, values):
    """Do not shadow callable builtins with a same-named input such as list.txt.

    Explicit $list references and parameters named list still use the complete
    input registry. Only implicit module-global injection needs this filter.
    """
    candidates = {
        key
        for key, value in values.items()
        if callable(getattr(builtins, key, None)) and not callable(value)
    }
    if not candidates:
        return values
    used = {
        node.func.id
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    hidden = candidates & used
    return {key: value for key, value in values.items() if key not in hidden}


def _wanted_inputs(source, arguments, entry):
    """Only external names and builder arguments can request auto loading.

    A local variable named data inside a loader of data.csv must never cause
    an additional read with an unrelated parser.
    """
    table = symtable.symtable(source, "figure.py", "exec")
    bound = {
        s.get_name()
        for s in table.get_symbols()
        if s.is_assigned() or s.is_imported() or s.is_namespace()
    }
    wanted = set()

    def collect(scope):
        for s in scope.get_symbols():
            if s.is_global() and s.is_referenced() and s.get_name() not in bound:
                wanted.add(s.get_name())
        for child in scope.get_children():
            collect(child)

    collect(table)
    defaults = {}
    for item in ast.parse(source).body:
        if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if entry is not None and item.name != entry:
            continue
        args = item.args
        positional = args.posonlyargs + args.args
        pairs = zip(
            positional + args.kwonlyargs,
            [None] * (len(positional) - len(args.defaults)) + args.defaults + args.kw_defaults,
        )
        for arg, default in pairs:
            if arg.arg in arguments:
                continue
            wanted.add(arg.arg)
            if isinstance(default, ast.Constant) and isinstance(default.value, str):
                defaults[arg.arg] = default.value
    explicit = {v[1:] for v in arguments.values() if is_reference(v)}
    return wanted | explicit, {k: v for k, v in defaults.items() if k not in explicit}


def resolve_inputs(folder, files, source, arguments, initial=None, *, entry=None, bindings=None):
    """Bind only referenced automatic variables. No second read for intrinsic loaders."""
    folder = Path(folder)
    wanted, defaults = _wanted_inputs(source, arguments, entry)
    values = dict(initial or {})
    info = {name: _describe(v) for name, v in values.items()}
    paths = {f["name"]: str(folder / f["name"]) for f in files}
    # Optional recipes for a pasted call. Record file *names* and input kinds,
    # never sample values, absolute paths or temporary session identifiers.
    if bindings is not None:
        bindings.update({key: ["external"] for key in values})
    if paths:
        values.setdefault("data_dir", folder)
        values.setdefault("data_files", paths)
        if bindings is not None:
            bindings.setdefault("data_dir", ["folder"])
            bindings.setdefault("data_files", ["files", list(paths)])

    def register(key, value, *recipe):
        if key in values or key in ("__name__", "__file__", "__builtins__", "__package__"):
            raise ValueError(f"Duplicate input variable '{key}'. Rename it under Data.")
        values[key] = value
        info[key] = _describe(value)
        if bindings is not None:
            bindings[key] = list(recipe)

    for f in files:
        name = f["name"]
        path = folder / name
        var = f["variable"]
        try:
            mode = f["mode"]
            chosen = AUTO.get(path.suffix.lower(), "path") if mode == "auto" else mode
            if var + "_path" in wanted:
                register(var + "_path", str(path), "path", name)
            if mode == "auto" and defaults.get(var) in (name, "./" + name):
                register(var, str(path), "path", name)
                continue
            if mode == "auto" and var not in wanted and chosen != "archive":
                continue
            if chosen == "archive" and mode == "auto" and var not in wanted:
                with zipfile.ZipFile(path) as z:
                    keys = {n.removesuffix(".npy") for n in z.namelist()}
                if not wanted.intersection(keys):
                    continue
            raw = _load(path, chosen)
            if chosen == "archive":
                for key, val in raw.items():
                    if (
                        key != var
                        and key in wanted
                        and key.isidentifier()
                        and not keyword.iskeyword(key)
                    ):
                        register(key, val, "archive", name, key)
            if mode != "auto" or var in wanted:
                register(var, raw, chosen, name)
        except Exception as exc:
            raise ValueError(f"{name} · {exc}") from exc
    return values, info


def referenced_inputs(source):
    """Find literal data references without evaluating code or accessing files."""
    import re
    from .workspace import safe_name

    if not isinstance(source, str) or len(source) > 2_000_000:
        return []
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return []
    names = {}

    def record(node, parameter=""):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            return
        value = node.value.removeprefix("./")
        if not re.search(
            r"\.(?:csv|tsv|txt|dat|json|npy|npz|sqlite3?|db|h5|hdf5|parquet|xlsx?|png|jpe?g|tiff?|webp)$",
            value,
            re.I,
        ):
            return
        # Browsers provide only the basename. Reconstruct ordinary relative
        # subfolders from a loader literal, never a user-supplied archive path.
        parts = value.split("/")
        if len(parts) > 8 or len(value) > 220 or any(p.startswith(".") for p in parts[:-1]):
            return
        try:
            for part in parts:
                safe_name(part)
        except ValueError:
            return
        if parameter or value not in names:
            names[value] = parameter

    # Many research scripts reuse a local path variable for successive
    # loads. Resolve only literal assignments in straight-line module code.
    # Do not execute Python or infer a path through conditional branches.
    literals = {}
    resolved = {}
    for statement in tree.body:
        if not isinstance(statement, (ast.Assign, ast.AnnAssign, ast.Expr)):
            literals.clear()
            continue
        value = statement.value
        if value is not None:
            for use in ast.walk(value):
                if isinstance(use, ast.Call) and use.args and isinstance(use.args[0], ast.Name):
                    first = use.args[0]
                    if first.id in literals:
                        resolved[use] = literals[first.id]
        targets = (
            statement.targets
            if isinstance(statement, ast.Assign)
            else [statement.target]
            if isinstance(statement, ast.AnnAssign)
            else []
        )
        for target in targets:
            if not isinstance(target, ast.Name):
                literals.clear()
            elif isinstance(value, ast.Constant) and isinstance(value.value, str):
                literals[target.id] = value
            else:
                literals.pop(target.id, None)

    truncated = False
    for obj in ast.walk(tree):
        if len(names) >= 50:
            truncated = True
            break
        if isinstance(obj, (ast.FunctionDef, ast.AsyncFunctionDef)):
            params = obj.args.posonlyargs + obj.args.args
            for p, v in zip(reversed(params), reversed(obj.args.defaults)):
                record(v, p.arg)
            for p, v in zip(obj.args.kwonlyargs, obj.args.kw_defaults):
                record(v, p.arg)
        if not isinstance(obj, ast.Call) or not obj.args:
            continue
        f = obj.func
        name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
        if name not in {
            "open",
            "load",
            "loadtxt",
            "genfromtxt",
            "read_csv",
            "read_excel",
            "read_table",
            "read_json",
            "read_parquet",
            "imread",
            "connect",
            "load_results",
            "File",
        }:
            continue
        if name in ("File", "open"):
            mode = (
                obj.args[1]
                if len(obj.args) > 1
                else next((k.value for k in obj.keywords if k.arg == "mode"), None)
            )
            if (
                isinstance(mode, ast.Constant)
                and isinstance(mode.value, str)
                and any(v in mode.value for v in "wax")
            ):
                continue
        record(resolved.get(obj, obj.args[0]))
    from collections import Counter

    counts = Counter(path.rsplit("/", 1)[-1].casefold() for path in names)
    result = []
    for path, param in names.items():
        name = path.rsplit("/", 1)[-1]
        row = {"name": name, "parameter": param}
        if path != name:
            row["relative"] = path
            if truncated or counts[name.casefold()] > 1:
                row["ambiguous"] = True
        result.append(row)
    return result


def relative_inputs(source, files):
    """One unambiguous reviewed basename per subpath. Never read ambient files."""
    present = {item["name"] for item in files}
    if not present or "/" not in source:
        return {}
    return {
        row["name"]: row["relative"]
        for row in referenced_inputs(source)
        if "relative" in row and not row.get("ambiguous") and row["name"] in present
    }


def stage_relative_inputs(folder, source, files):
    """Populate a fresh private run folder. Do not write to the user's cwd."""
    import shutil

    root = Path(folder).resolve(strict=True)
    for name, relative in relative_inputs(source, files).items():
        original = root / name
        if original.is_symlink() or original.resolve(strict=True).parent != root:
            raise ValueError("A staged input must be a local file.")
        parent = root
        for part in relative.split("/")[:-1]:
            parent = parent / part
            if parent.is_symlink() or not parent.resolve().is_relative_to(root):
                raise ValueError("A staged input folder cannot point outside the run.")
            parent.mkdir(exist_ok=True)
        with original.open("rb") as src, (parent / name).open("xb") as dest:
            shutil.copyfileobj(src, dest)
