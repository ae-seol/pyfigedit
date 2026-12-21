"""Explicitly opt-in, standalone reproducibility ZIPs for a captured session."""

from __future__ import annotations

import ast
import importlib.metadata
import io
import json
import keyword
import zipfile
from pathlib import Path

from . import inputs
from .workspace import MAX_BYTES, MAX_FILES, MODES, safe_name

_RUNNER = '''"""Run the edited plot with this bundle's copied inputs. No PyFigEdit required."""
import argparse
import importlib.util
import inspect
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show", action="store_true", help="Show interactively instead of saving")
    parser.add_argument("--format", choices=("pdf", "png", "both"), default="both")
    parser.add_argument("--output", default="figure", help="Output filename prefix (relative to this bundle)")
    parser.add_argument("--dpi", type=int, default=300, help="PNG resolution")
    options = parser.parse_args()
    if options.dpi < 1:
        parser.error("--dpi must be positive")
    root = Path(__file__).resolve().parent
    data = root / "data"
    output = Path(options.output).expanduser()
    if not output.is_absolute():
        output = root / output
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if not options.show:
        import matplotlib
        matplotlib.use("Agg", force=True)
    sys.path[:0] = [str(root), str(data)]
    from _bundle_inputs import is_reference, resolve_inputs, source_globals
    values, _ = resolve_inputs(data, manifest["files"], manifest["source"], manifest["arguments"],
                               entry=manifest["entry"])
    # Intrinsic loaders such as read_csv('measurements.csv') use copied inputs.
    os.chdir(data)
    spec = importlib.util.spec_from_file_location("edited_figure", root / "edited_figure.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    module.__dict__.update(source_globals(manifest["source"], values))
    module.__file__ = str(data / manifest["filename"])
    builder = getattr(module, manifest["entry"] or "make_figure")
    signature = inspect.signature(builder)
    arguments = {}
    for name, value in manifest["arguments"].items():
        if is_reference(value):
            key = value[1:]
            if key not in values:
                raise ValueError("Runtime input reference is missing: " + value)
            value = values[key]
        arguments[name] = value
    if not manifest["entry"]:
        # Script arguments are globals, including unused names; the generated
        # wrapper exposes only the free names actually required by the script.
        module.__dict__.update(arguments)
        arguments = {name: value for name, value in arguments.items()
                     if name in signature.parameters}
    for name, parameter in signature.parameters.items():
        if name not in arguments and name in values and parameter.kind not in (
                parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD):
            arguments[name] = values[name]
    positional = []
    for name, parameter in signature.parameters.items():
        if parameter.kind is parameter.POSITIONAL_ONLY:
            if name in arguments:
                positional.append(arguments.pop(name))
            elif parameter.default is not parameter.empty:
                positional.append(parameter.default)
    signature.bind(*positional, **arguments)
    figure = builder(*positional, **arguments)
    if not hasattr(figure, "savefig"):
        raise TypeError("The exported builder did not return a Matplotlib Figure")
    if options.show:
        import matplotlib.pyplot as plt
        plt.show()
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        formats = ("pdf", "png") if options.format == "both" else (options.format,)
        for extension in formats:
            destination = output.with_suffix("." + extension)
            figure.savefig(destination, dpi=options.dpi)
            print(destination)


if __name__ == "__main__":
    main()
'''

_README = """Standalone edited Matplotlib figure
===================================

This optional bundle contains your authored Python source, explicit arguments,
edited figure code and copies of the selected temporary input files. Review
them before sharing. It contains no PyFigEdit installation or serialized Python
objects. NumPy files are loaded with allow_pickle=False.

Use Python 3.10 or later in a virtual environment:

    python -m pip install -r requirements.txt
    python run.py

The default command writes figure.pdf (vector PDF, except authored raster
artists) and figure.png next to run.py. Other examples:

    python run.py --format pdf --output results/edited
    python run.py --format png --dpi 600
    python run.py --show

Only --show requests an interactive window. The generated edited_figure.py can
also be imported or pasted into a notebook; call its builder with fresh data.
Original authored show/close/savefig calls are suppressed in captured exports.

Edit explicit arguments in manifest.json or replace copied files under data/ to
rerun with new data. Automatic CSV/NPZ/name matching uses the same input rules as
the original session. NPZ keys can supply individual function parameters. The
runner uses data/ as its working directory for intrinsic relative file loaders.
The source filename is also represented inside data/ for __file__-relative
loaders. The source filename itself need not exist as an input file.

Reproducibility limit: this bundle copies only explicitly staged snapshot files.
Uncopied ambient globals, database connections, external modules, absolute
paths, network services, environment credentials and other external data are
not captured. Supply these yourself, rewrite them as parameters or stage the
required input files. Authored source and explicit arguments can already contain
paths or secrets; the bundle does not inspect or redact your authored content.
requirements.txt records available versions for detected distributions, not a
complete environment lock. Additional local/library dependencies may be needed.
"""


def _input_code() -> str:
    """Copy the actual resolver, excluding its one package-local constant import."""
    tree = ast.parse(Path(inputs.__file__).read_text(encoding="utf-8"))
    tree.body = [
        node for node in tree.body if not (isinstance(node, ast.ImportFrom) and node.level)
    ]
    tree.body.insert(
        1,
        ast.Assign(
            targets=[ast.Name(id="MAX_BYTES", ctx=ast.Store())], value=ast.Constant(value=MAX_BYTES)
        ),
    )
    # The future statement, when present, must precede the injected constant.
    futures = [
        node
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "__future__"
    ]
    tree.body = [node for node in tree.body if node not in futures]
    offset = (
        1
        if (
            tree.body
            and isinstance(tree.body[0], ast.Expr)
            and isinstance(tree.body[0].value, ast.Constant)
            and isinstance(tree.body[0].value.value, str)
        )
        else 0
    )
    tree.body[offset:offset] = futures
    return ast.unparse(ast.fix_missing_locations(tree)) + "\n"


def _requirements(source: str, edited_code: str, files: list[dict]) -> str:
    distributions = {"matplotlib", "numpy"}
    modules = set()
    for text in (source, edited_code):
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                modules.add(node.module.split(".")[0])
    if any(
        item["mode"] == "table"
        or (item["mode"] == "auto" and Path(item["name"]).suffix.lower() in {".csv", ".tsv"})
        for item in files
    ):
        distributions.add("pandas")
    if any(
        item["mode"] == "image"
        or (
            item["mode"] == "auto"
            and Path(item["name"]).suffix.lower() in {".png", ".jpg", ".jpeg", ".tif", ".tiff"}
        )
        for item in files
    ):
        distributions.add("Pillow")
    available = importlib.metadata.packages_distributions()
    for module in modules:
        distributions.update(available.get(module, []))
    lines = ["# Installed versions at export time; add any uncopied local dependencies."]
    for name in sorted(distributions, key=str.lower):
        try:
            version = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            lines.append(name)
        else:
            lines.append(f"{name}=={version}")
    return "\n".join(lines) + "\n"


def make_bundle(
    doc: dict, edited_code: str, actual_entry: str, directory: Path, files: list[dict]
) -> bytes:
    """Package only explicit arguments, authored code and contained snapshot files.

    This function never runs plotting source, follows data links, reads ambient
    paths from arguments, or serializes live Python objects.
    """
    if not isinstance(doc, dict) or not isinstance(edited_code, str):
        raise TypeError("Bundle requires a project dictionary and edited Python source.")
    compile(edited_code, "edited_figure.py", "exec")
    source = doc.get("source", "")
    ast.parse(source)
    if actual_entry and not actual_entry.isidentifier():
        raise ValueError("Bundle entry must be a Python function name.")
    if not isinstance(files, list) or len(files) > MAX_FILES:
        raise ValueError("Invalid snapshot file metadata.")
    original_directory = Path(directory)
    if original_directory.is_symlink():
        raise ValueError("The snapshot directory must not be a symbolic link.")
    folder = original_directory.resolve(strict=True)
    if not folder.is_dir():
        raise ValueError("The snapshot directory does not exist.")
    copied: list[tuple[str, bytes]] = []
    metadata = []
    seen = set()
    total = 0
    for item in files:
        name = safe_name(item["name"])
        if name.casefold() in seen:
            raise ValueError("Duplicate snapshot filenames are not supported.")
        seen.add(name.casefold())
        variable = item["variable"]
        mode = item["mode"]
        if (
            not isinstance(variable, str)
            or not variable.isidentifier()
            or keyword.iskeyword(variable)
        ):
            raise ValueError("Invalid snapshot variable name.")
        if mode not in MODES:
            raise ValueError("Invalid snapshot file loading mode.")
        candidate = folder / name
        resolved = candidate.resolve(strict=True)
        if candidate.is_symlink() or resolved.parent != folder or not resolved.is_file():
            raise ValueError("Bundle data must be ordinary files inside the snapshot directory.")
        size = resolved.stat().st_size
        total += size
        if total > MAX_BYTES:
            raise ValueError("Snapshot data exceeds the bundle size limit.")
        content = resolved.read_bytes()
        copied.append((name, content))
        metadata.append({"name": name, "variable": variable, "mode": mode, "size": len(content)})
    manifest = {
        "format": "pyfigedit-repro/1",
        "filename": safe_name(doc.get("filename") or "figure.py"),
        "entry": actual_entry,
        "source": source,
        "arguments": doc.get("arguments", {}),
        "files": metadata,
    }
    if not isinstance(manifest["arguments"], dict):
        raise ValueError("Bundle arguments must be a JSON object.")
    try:
        manifest_json = json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise ValueError(
            "Bundle arguments must contain JSON values; live Python objects are not embedded."
        ) from error
    with io.BytesIO() as buffer:
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=2) as archive:
            archive.writestr("edited_figure.py", edited_code)
            archive.writestr("run.py", _RUNNER)
            archive.writestr("_bundle_inputs.py", _input_code())
            archive.writestr("manifest.json", manifest_json)
            archive.writestr("requirements.txt", _requirements(source, edited_code, metadata))
            archive.writestr("README.txt", _README)
            archive.writestr("data/", b"")
            relative = inputs.relative_inputs(source, metadata) if not doc.get("cwd") else {}
            for name, content in copied:
                archive.writestr("data/" + name, content)
                if name in relative:
                    archive.writestr("data/" + relative[name], content)
        return buffer.getvalue()
